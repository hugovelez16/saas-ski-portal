"""Caso de uso: despachar avisos pendientes (issue #97). Se ejecuta fuera de la peticion.

Por aviso de empresa: envia a cada suscripcion activa del destinatario. Un 404/410 deshabilita esa suscripcion sin
reintento; otro fallo reintenta hasta MAX_ATTEMPTS y acaba `fallido`. Si no queda ninguna suscripcion que
responda, y el ajuste de respaldo esta activo para el kind, envia email; si no, el aviso queda `descartado`.
Los avisos sin company_id son de plataforma para el PA (#467) y se despachan en AdminNotificationDispatcher.
Huerfanos (sin deliver_after, #531): los de mas de ORPHAN_MAX_AGE_HOURS pasan a descartado sin envio.
Cada aviso se despacha aislado: una excepcion hace rollback(), deja el aviso fallido si llego a cargarse como
pendiente y el lote sigue. Al final borra, como mucho CLEANUP_BATCH_SIZE, los avisos de mas de RETENTION_DAYS dias.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from src.push.application.subscription_delivery import DELIVERED, FAILED, send_to_subscription
from src.push.application.use_cases.dispatch_admin_notification import AdminNotificationDispatcher
from src.push.domain.entities.notification_event import (
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    NotificationEvent,
)
from src.push.domain.entities.push_preferences import PushPreferences
from src.push.domain.notification_policy import (
    CLEANUP_BATCH_SIZE,
    EMAIL_FALLBACK_KINDS,
    ORPHAN_MAX_AGE_HOURS,
    RETENTION_DAYS,
    kind_preference_field,
    quiet_window_end,
)
from src.push.domain.ports.admin_notification_preferences_repository_port import (
    AdminNotificationPreferencesRepositoryPort,
)
from src.push.domain.ports.backup_email_port import BackupEmailPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort
from src.push.domain.ports.push_preferences_repository_port import PushPreferencesRepositoryPort
from src.push.domain.ports.push_sender_port import PushSenderPort
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort

logger = logging.getLogger(__name__)


def _push_allowed(prefs: PushPreferences | None, kind: str) -> bool:
    """Sin fila de preferencias el push esta apagado por defecto (#99)."""
    if prefs is None or not prefs.push_enabled:
        return False
    return bool(getattr(prefs, kind_preference_field(kind)))


async def _recover_after_error(events: NotificationEventRepositoryPort, event_id: str, loaded: bool) -> None:
    """Revierte la sesion y, si el aviso ya era pendiente al fallar, lo marca fallido. Nunca propaga (#531)."""
    try:
        await events.rollback()
    except Exception:
        logger.exception("Fallo el rollback tras el error del aviso %s", event_id)
    if not loaded:
        return
    try:
        await events.mark_status(event_id, STATUS_FAILED)
    except Exception:
        logger.exception("No se pudo marcar fallido el aviso %s", event_id)
        try:
            # El UPDATE fallido deja abortada la transaccion en PostgreSQL y afectaria al siguiente aviso.
            await events.rollback()
        except Exception:
            logger.exception("Fallo el rollback tras el error del aviso %s", event_id)


class DispatchNotificationUseCase:
    def __init__(
        self,
        *,
        events: NotificationEventRepositoryPort,
        settings: NotificationSettingsRepositoryPort,
        subscriptions: PushSubscriptionRepositoryPort,
        sender: PushSenderPort,
        backup_email: BackupEmailPort,
        preferences: PushPreferencesRepositoryPort,
        now: Callable[[], datetime],
        sleep: Callable[[float], Awaitable[Any]],
        admin_preferences: AdminNotificationPreferencesRepositoryPort | None = None,
    ):
        self._events = events
        self._settings = settings
        self._subscriptions = subscriptions
        self._sender = sender
        self._backup_email = backup_email
        self._preferences = preferences
        self._now = now
        self._sleep = sleep
        self._admin = AdminNotificationDispatcher(
            events=events,
            subscriptions=subscriptions,
            sender=sender,
            backup_email=backup_email,
            admin_preferences=admin_preferences,
            now=now,
            sleep=sleep,
        )

    async def execute(self, event_ids: list[str]) -> None:
        for event_id in event_ids:
            await self._dispatch_isolated(str(event_id))
        cutoff = self._now() - timedelta(days=RETENTION_DAYS)
        await self._events.delete_older_than(cutoff, CLEANUP_BATCH_SIZE)

    async def _dispatch_isolated(self, event_id: str) -> None:
        """Despacha un aviso sin dejar que su excepcion detenga el lote (#531). CancelledError se propaga."""
        loaded = False
        try:
            event = await self._events.get_by_id(event_id)
            if event is None or event.status != STATUS_PENDING:
                return
            loaded = True
            await self._dispatch(event)
        except Exception:
            logger.exception("Fallo el despacho del aviso %s", event_id)
            await _recover_after_error(self._events, event_id, loaded)

    async def _dispatch(self, event: NotificationEvent) -> None:
        now = self._now()
        if event.expires_at is not None and event.expires_at <= now:
            # Turno ya empezado: el aviso ya no tiene sentido (#99).
            await self._events.mark_status(event.id, STATUS_DISCARDED)
            return
        if event.deliver_after is None and event.created_at <= now - timedelta(hours=ORPHAN_MAX_AGE_HOURS):
            # Huerfano demasiado antiguo: nadie lo espera ya, no se envia (#531).
            await self._events.mark_status(event.id, STATUS_DISCARDED)
            return
        if event.deliver_after is not None and event.deliver_after > now:
            return
        if event.company_id is None:
            await self._admin.dispatch(event)
            return
        prefs = await self._preferences.get(event.company_id, event.target_user_id)
        if not _push_allowed(prefs, event.kind):
            await self._fallback_or_discard(event)
            return
        quiet_end = quiet_window_end(now, prefs.quiet_hours)
        if quiet_end is not None:
            if event.expires_at is not None and event.expires_at <= quiet_end:
                await self._events.mark_status(event.id, STATUS_DISCARDED)
            else:
                await self._events.defer(event.id, quiet_end)
            return
        await self._send(event)

    async def _send(self, event: NotificationEvent) -> None:
        now = self._now()
        subscriptions = await self._subscriptions.list_active_by_user(event.target_user_id)
        outcomes = [await self._send_to_subscription(event, sub) for sub in subscriptions]

        if DELIVERED in outcomes:
            await self._events.mark_status(event.id, STATUS_SENT, now)
        elif FAILED in outcomes:
            await self._events.mark_status(event.id, STATUS_FAILED)
        else:
            # Sin suscripcion que responda (ninguna activa, o todas dadas de baja por 404/410).
            await self._fallback_or_discard(event)

    async def _send_to_subscription(self, event: NotificationEvent, sub: Any) -> str:
        return await send_to_subscription(
            event=event,
            sub=sub,
            sender=self._sender,
            subscriptions=self._subscriptions,
            events=self._events,
            now=self._now,
            sleep=self._sleep,
        )

    async def _fallback_or_discard(self, event: NotificationEvent) -> None:
        settings = await self._settings.get(event.company_id)
        wants_email = bool(settings and settings.email_fallback) and event.kind in EMAIL_FALLBACK_KINDS
        if not wants_email:
            await self._events.mark_status(event.id, STATUS_DISCARDED)
            return
        try:
            await self._backup_email.send_notification(event.target_user_id, event)
        except Exception:
            logger.exception("Fallo el email de respaldo del aviso %s", event.id)
            await self._events.mark_status(event.id, STATUS_FAILED)
            return
        await self._events.mark_status(event.id, STATUS_SENT, self._now())
