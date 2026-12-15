"""Caso de uso: encolar un aviso de plataforma para cada administrador de plataforma activo (issue #467).

Un NotificationEvent por PA con company_id NULL. Los avisos se confirman antes de encolar, para que el despacho los
vea desde su propia sesion. Sin destinatarios no inserta nada. Cualquier fallo se registra y no se propaga: el
flujo que origina el aviso (registro, soporte, bucle) no cambia por ello.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime

from src.push.domain.admin_notification_policy import build_admin_payload
from src.push.domain.entities.notification_event import STATUS_PENDING, NotificationEvent
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.domain.ports.platform_admin_recipients_port import PlatformAdminRecipientsPort

logger = logging.getLogger(__name__)


class EnqueuePlatformAdminNotificationUseCase:
    def __init__(
        self,
        *,
        recipients: PlatformAdminRecipientsPort,
        events: NotificationEventRepositoryPort,
        queue: NotificationQueuePort,
        now: Callable[[], datetime],
    ):
        self._recipients = recipients
        self._events = events
        self._queue = queue
        self._now = now

    async def execute(self, *, kind: str, count: int | None = None, created_by: str | None = None) -> list[str]:
        """Devuelve los ids de los avisos encolados (vacia si no hubo ninguno). Nunca lanza excepcion."""
        try:
            return await self._enqueue(kind=kind, count=count, created_by=created_by)
        except Exception:
            logger.exception("No se pudieron encolar los avisos de plataforma de tipo %s", kind)
            return []

    async def _enqueue(self, *, kind: str, count: int | None, created_by: str | None) -> list[str]:
        payload = build_admin_payload(kind, count)
        admin_ids = await self._recipients.list_active_admin_ids()
        if not admin_ids:
            return []
        now = self._now()
        events = [
            NotificationEvent(
                id=str(uuid.uuid4()),
                company_id=None,
                kind=kind,
                target_user_id=str(admin_id),
                title=payload["title"],
                body=payload["body"],
                url=payload["url"],
                created_by=created_by,
                created_at=now,
                sent_at=None,
                status=STATUS_PENDING,
                attempts=0,
                deliver_after=None,
                expires_at=None,
            )
            for admin_id in admin_ids
        ]
        await self._events.add_all(events)
        event_ids = [event.id for event in events]
        self._queue.enqueue(event_ids)
        return event_ids
