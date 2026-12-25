"""Despacho de un aviso de plataforma para el administrador de plataforma (PA), issue #467.

Lo llama DispatchNotificationUseCase cuando el aviso no tiene company_id. Sin preferencias el push esta apagado;
el push va a todas las suscripciones activas del PA. Las horas de silencio aplazan P2 y P3 sin enviar nada. El
correo (solo operativo) sigue la regla de admin_email_wanted. Un fallo de correo se registra y no se propaga.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from src.push.application.subscription_delivery import DELIVERED, FAILED, send_to_subscription
from src.push.domain.admin_notification_policy import (
    ADMIN_EMAIL_ACTION_LABEL,
    admin_email_wanted,
    admin_push_allowed,
    ignores_quiet_hours,
)
from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
from src.push.domain.entities.notification_event import (
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_SENT,
    NotificationEvent,
)
from src.push.domain.notification_policy import quiet_window_end
from src.push.domain.ports.admin_notification_preferences_repository_port import (
    AdminNotificationPreferencesRepositoryPort,
)
from src.push.domain.ports.backup_email_port import BackupEmailPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.push_sender_port import PushSenderPort
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort

logger = logging.getLogger(__name__)


class AdminNotificationDispatcher:
    def __init__(
        self,
        *,
        events: NotificationEventRepositoryPort,
        subscriptions: PushSubscriptionRepositoryPort,
        sender: PushSenderPort,
        backup_email: BackupEmailPort,
        admin_preferences: AdminNotificationPreferencesRepositoryPort | None,
        now: Callable[[], datetime],
        sleep: Callable[[float], Awaitable[Any]],
    ):
        self._events = events
        self._subscriptions = subscriptions
        self._sender = sender
        self._backup_email = backup_email
        self._admin_preferences = admin_preferences
        self._now = now
        self._sleep = sleep

    async def dispatch(self, event: NotificationEvent) -> None:
        now = self._now()
        prefs = await self._load_prefs(event.target_user_id)
        outcomes: list[str] = []
        if admin_push_allowed(prefs, event.kind):
            quiet_end = None if ignores_quiet_hours(event.kind) else quiet_window_end(now, prefs.quiet_hours)
            if quiet_end is not None:
                await self._events.defer(event.id, quiet_end)
                return
            outcomes = await self._push(event)

        push_delivered = DELIVERED in outcomes
        email_sent = False
        email_failed = False
        if admin_email_wanted(prefs, event.kind, push_delivered=push_delivered):
            try:
                await self._backup_email.send_notification(
                    event.target_user_id, event, action_label=ADMIN_EMAIL_ACTION_LABEL
                )
            except Exception:
                logger.exception("Fallo el correo del aviso de plataforma %s", event.id)
                email_failed = True
            else:
                email_sent = True

        if push_delivered or email_sent:
            await self._events.mark_status(event.id, STATUS_SENT, now)
        elif FAILED in outcomes or email_failed:
            await self._events.mark_status(event.id, STATUS_FAILED)
        else:
            await self._events.mark_status(event.id, STATUS_DISCARDED)

    async def _load_prefs(self, user_id: str) -> AdminNotificationPreferences | None:
        if self._admin_preferences is None:
            return None
        return await self._admin_preferences.get(str(user_id))

    async def _push(self, event: NotificationEvent) -> list[str]:
        subscriptions = await self._subscriptions.list_active_by_user(event.target_user_id)
        return [
            await send_to_subscription(
                event=event,
                sub=sub,
                sender=self._sender,
                subscriptions=self._subscriptions,
                events=self._events,
                now=self._now,
                sleep=self._sleep,
            )
            for sub in subscriptions
        ]
