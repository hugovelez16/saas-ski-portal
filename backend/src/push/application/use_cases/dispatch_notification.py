"""Caso de uso: despachar avisos de turno pendientes (issue #97). Se ejecuta fuera de la peticion.

Por aviso: envia a cada suscripcion activa del destinatario. Un 404/410 deshabilita esa suscripcion sin
reintento; otro fallo reintenta hasta MAX_ATTEMPTS y acaba `fallido`. Si no queda ninguna suscripcion que
responda, y el ajuste de respaldo esta activo para el kind, envia email; si no, el aviso queda `descartado`.
Al final borra, como mucho CLEANUP_BATCH_SIZE, los avisos de mas de RETENTION_DAYS dias.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from src.push.domain.entities.notification_event import (
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    NotificationEvent,
)
from src.push.domain.notification_policy import (
    CLEANUP_BATCH_SIZE,
    EMAIL_FALLBACK_KINDS,
    MAX_ATTEMPTS,
    RETENTION_DAYS,
    RETRY_BASE_SECONDS,
)
from src.push.domain.ports.backup_email_port import BackupEmailPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort

logger = logging.getLogger(__name__)

_DELIVERED = "delivered"
_GONE = "gone"
_FAILED = "failed"


class DispatchNotificationUseCase:
    def __init__(
        self,
        *,
        events: NotificationEventRepositoryPort,
        settings: NotificationSettingsRepositoryPort,
        subscriptions: PushSubscriptionRepositoryPort,
        sender: PushSenderPort,
        backup_email: BackupEmailPort,
        now: Callable[[], datetime],
        sleep: Callable[[float], Awaitable[Any]],
    ):
        self._events = events
        self._settings = settings
        self._subscriptions = subscriptions
        self._sender = sender
        self._backup_email = backup_email
        self._now = now
        self._sleep = sleep

    async def execute(self, event_ids: list[str]) -> None:
        for event_id in event_ids:
            event = await self._events.get_by_id(str(event_id))
            if event is None or event.status != STATUS_PENDING:
                continue
            await self._dispatch(event)
        cutoff = self._now() - timedelta(days=RETENTION_DAYS)
        await self._events.delete_older_than(cutoff, CLEANUP_BATCH_SIZE)

    async def _dispatch(self, event: NotificationEvent) -> None:
        now = self._now()
        subscriptions = await self._subscriptions.list_active_by_user(event.target_user_id)
        outcomes = [await self._send_to_subscription(event, sub) for sub in subscriptions]

        if _DELIVERED in outcomes:
            await self._events.mark_status(event.id, STATUS_SENT, now)
        elif _FAILED in outcomes:
            await self._events.mark_status(event.id, STATUS_FAILED)
        else:
            # Sin suscripcion que responda (ninguna activa, o todas dadas de baja por 404/410).
            await self._fallback_or_discard(event)

    async def _send_to_subscription(self, event: NotificationEvent, sub: Any) -> str:
        payload = {"title": event.title, "body": event.body, "url": event.url}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                await self._sender.send(sub, payload)
            except PushSubscriptionGoneError:
                await self._subscriptions.mark_disabled(sub.id, self._now())
                return _GONE
            except PushSendError:
                await self._events.increment_attempts(event.id)
                if attempt < MAX_ATTEMPTS:
                    await self._sleep(RETRY_BASE_SECONDS * attempt)
            else:
                await self._subscriptions.mark_success(sub.id, self._now())
                return _DELIVERED
        return _FAILED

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
