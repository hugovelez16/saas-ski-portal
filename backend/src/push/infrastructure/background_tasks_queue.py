"""Cola de despacho de avisos de turno sobre `BackgroundTasks` de FastAPI (issue #97).

`enqueue` solo registra la tarea y vuelve: el envio ocurre despues de la respuesta. El despacho abre su propia
sesion de BD (no la de la peticion, que ya esta cerrada cuando corre la tarea).
"""

import asyncio
import logging
from datetime import UTC, datetime

import database
from fastapi import BackgroundTasks

from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.infrastructure.backup_email_sender import EmailBackupSender
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.notification_settings_repository import SqlAlchemyNotificationSettingsRepository
from src.push.infrastructure.push_subscription_repository import SqlAlchemyPushSubscriptionRepository
from src.push.infrastructure.webpush_sender import WebPushSender

logger = logging.getLogger(__name__)


class BackgroundTasksQueue(NotificationQueuePort):
    def __init__(self, background_tasks: BackgroundTasks):
        self._background_tasks = background_tasks

    def enqueue(self, event_ids: list[str]) -> None:
        self._background_tasks.add_task(dispatch_notifications_job, list(event_ids))


async def dispatch_notifications_job(event_ids: list[str]) -> None:
    """Tarea de fondo: despacha los avisos con una sesion propia. Registra los fallos y no los propaga."""
    db = database.SessionLocal()
    try:
        use_case = DispatchNotificationUseCase(
            events=SqlAlchemyNotificationEventRepository(db),
            settings=SqlAlchemyNotificationSettingsRepository(db),
            subscriptions=SqlAlchemyPushSubscriptionRepository(db),
            sender=WebPushSender(),
            backup_email=EmailBackupSender(db),
            now=lambda: datetime.now(UTC),
            sleep=asyncio.sleep,
        )
        await use_case.execute(event_ids)
    except Exception:
        logger.exception("Fallo el despacho de avisos de turno")
    finally:
        db.close()
