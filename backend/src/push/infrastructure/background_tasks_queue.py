"""Cola de despacho de avisos de turno sobre `BackgroundTasks` de FastAPI (issue #97).

`enqueue` solo registra la tarea y vuelve: el envio ocurre despues de la respuesta. El despacho abre su propia
sesion de BD (no la de la peticion, que ya esta cerrada cuando corre la tarea).
"""

import asyncio
import logging
from datetime import UTC, datetime

import database
from fastapi import BackgroundTasks

from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.application.use_cases.generate_work_log_reminders import GenerateWorkLogRemindersUseCase
from src.push.domain.notification_policy import CLEANUP_BATCH_SIZE, PUSH_HEARTBEAT_MAX_AGE_SECONDS
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.infrastructure.admin_notification_preferences_repository import (
    SqlAlchemyAdminNotificationPreferencesRepository,
)
from src.push.infrastructure.backup_email_sender import EmailBackupSender
from src.push.infrastructure.broadcast_adapters import SqlAlchemyPushModuleGuard
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.notification_settings_repository import SqlAlchemyNotificationSettingsRepository
from src.push.infrastructure.operational_alerts import evaluate_operational_alerts
from src.push.infrastructure.push_preferences_repository import SqlAlchemyPushPreferencesRepository
from src.push.infrastructure.push_subscription_repository import SqlAlchemyPushSubscriptionRepository
from src.push.infrastructure.webpush_sender import WebPushSender
from src.push.infrastructure.work_log_reminder_source import SqlAlchemyWorkLogReminderSource

logger = logging.getLogger(__name__)

# Referencias fuertes a los jobs en curso: asyncio solo guarda una debil y podrian recogerse por el GC.
_detached_jobs: set[asyncio.Task] = set()

# Latido del bucle de avisos en memoria del proceso (issue #472). Lo escribe `push_notifications_loop` tras
# cada ciclo completado y lo lee `/health`. No se comparte entre procesos. Indica solo que el bucle sigue
# vivo: `process_pending_notifications_job` captura los errores de sus pasos, asi que el latido no garantiza
# que los avisos se procesaran bien.
_push_loop_last_heartbeat: datetime | None = None


def record_push_loop_heartbeat(now: datetime | None = None) -> None:
    """Registra el instante del ultimo ciclo completado del bucle de avisos.

    Un ciclo completado no implica avisos enviados sin errores: los errores de los pasos se capturan dentro del job.
    """
    global _push_loop_last_heartbeat
    _push_loop_last_heartbeat = now if now is not None else datetime.now(UTC)


def reset_push_loop_heartbeat() -> None:
    """Borra el latido registrado (uso en tests)."""
    global _push_loop_last_heartbeat
    _push_loop_last_heartbeat = None


def push_loop_status(now: datetime | None = None) -> dict:
    """Estado del latido para `/health`: instante ISO 8601 UTC del ultimo ciclo y si esta dentro del limite."""
    if _push_loop_last_heartbeat is None:
        return {"last_heartbeat": None, "on_time": False}
    current = now if now is not None else datetime.now(UTC)
    age_seconds = (current - _push_loop_last_heartbeat).total_seconds()
    return {
        "last_heartbeat": _push_loop_last_heartbeat.astimezone(UTC).isoformat(),
        "on_time": age_seconds <= PUSH_HEARTBEAT_MAX_AGE_SECONDS,
    }


class BackgroundTasksQueue(NotificationQueuePort):
    def __init__(self, background_tasks: BackgroundTasks):
        self._background_tasks = background_tasks

    def enqueue(self, event_ids: list[str]) -> None:
        self._background_tasks.add_task(dispatch_notifications_job, list(event_ids))


class DetachedNotificationQueue(NotificationQueuePort):
    """Cola que programa el despacho con `asyncio.create_task` en lugar de `BackgroundTasks` (issue #470).

    Motivo: FastAPI descarta las tareas de fondo cuando la respuesta es de error (422, 429, 400), y los avisos de
    abuso de registro se generan justo en esas respuestas. Debe llamarse dentro del bucle de eventos en ejecucion.
    """

    def enqueue(self, event_ids: list[str]) -> None:
        task = asyncio.get_running_loop().create_task(dispatch_notifications_job(list(event_ids)))
        _detached_jobs.add(task)
        task.add_done_callback(_detached_jobs.discard)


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
            preferences=SqlAlchemyPushPreferencesRepository(db),
            admin_preferences=SqlAlchemyAdminNotificationPreferencesRepository(db),
            now=lambda: datetime.now(UTC),
            sleep=asyncio.sleep,
        )
        await use_case.execute(event_ids)
    except Exception:
        logger.exception("Fallo el despacho de avisos de turno")
    finally:
        db.close()


async def process_pending_notifications_job() -> None:
    """Pasada periodica (#99): genera los recordatorios de turno y despacha los avisos aplazados y huerfanos que toca enviar.

    Usa una sesion propia por paso. Registra los fallos y no los propaga, para que el bucle siga vivo.
    Al final evalua los avisos operativos al PA (#471); un fallo de esa evaluacion no interrumpe nada.
    """
    created_ids = await _generate_reminders_job()
    due_ids = await _list_due_ids_job()
    cycle_failed = created_ids is None or due_ids is None
    ids = list(dict.fromkeys([*(created_ids or []), *(due_ids or [])]))
    if ids:
        await dispatch_notifications_job(ids)
    try:
        alert_ids = await evaluate_operational_alerts(cycle_failed=cycle_failed)
        if alert_ids:
            await dispatch_notifications_job(alert_ids)
    except Exception:
        logger.exception("Fallo la evaluacion de avisos operativos al administrador de plataforma")


async def _generate_reminders_job() -> list[str] | None:
    """Ids de los recordatorios creados, o None si el paso fallo."""
    db = database.SessionLocal()
    try:
        use_case = GenerateWorkLogRemindersUseCase(
            company_repo=SqlAlchemyCompanyRepository(db),
            source=SqlAlchemyWorkLogReminderSource(db),
            preferences=SqlAlchemyPushPreferencesRepository(db),
            events=SqlAlchemyNotificationEventRepository(db),
            settings=SqlAlchemyNotificationSettingsRepository(db),
            module_guard=SqlAlchemyPushModuleGuard(db),
            now=lambda: datetime.now(UTC),
        )
        return await use_case.execute()
    except Exception:
        logger.exception("Fallo la generacion de recordatorios de turno")
        return None
    finally:
        db.close()


async def _list_due_ids_job() -> list[str] | None:
    """Ids de los avisos aplazados vencidos y de los huerfanos a reintentar, o None si la consulta fallo."""
    db = database.SessionLocal()
    try:
        return await SqlAlchemyNotificationEventRepository(db).list_due_pending_ids(
            datetime.now(UTC), CLEANUP_BATCH_SIZE
        )
    except Exception:
        logger.exception("Fallo la consulta de avisos aplazados y huerfanos pendientes")
        return None
    finally:
        db.close()
