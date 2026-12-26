"""Disparadores inmediatos de avisos operativos (#471): correo de verificacion fallido y Redis caido.

Usan el mismo cooldown de 30 min en BD que el bucle periodico y despachan el aviso en segundo plano. Nunca lanzan:
quien los llama (flujo de registro o limitador de tasa) no debe ver ningun fallo de este aviso.
"""

import asyncio
import logging
from datetime import UTC, datetime

import database

from src.push.domain.entities.notification_event import KIND_PA_REDIS_UNAVAILABLE, KIND_PA_VERIFICATION_EMAIL_FAILED
from src.push.infrastructure.background_tasks_queue import DetachedNotificationQueue
from src.push.infrastructure.operational_alerts import emit_platform_alert

logger = logging.getLogger(__name__)

# Referencias fuertes a las tareas programadas: asyncio solo guarda una debil.
_pending_alerts: set[asyncio.Task] = set()


async def _emit_now(kind: str) -> None:
    db = database.SessionLocal()
    try:
        await emit_platform_alert(
            db,
            kind=kind,
            count=None,
            now=datetime.now(UTC),
            queue=DetachedNotificationQueue(),
        )
    finally:
        db.close()


async def alert_verification_email_failed() -> None:
    """Aviso inmediato al PA cuando falla el envio del correo de verificacion o reenvio (#471)."""
    try:
        await _emit_now(KIND_PA_VERIFICATION_EMAIL_FAILED)
    except Exception:
        logger.exception("No se pudo crear el aviso de fallo de correo de verificacion")


async def _alert_redis_down() -> None:
    try:
        await _emit_now(KIND_PA_REDIS_UNAVAILABLE)
    except Exception:
        logger.exception("No se pudo crear el aviso de Redis caido")


def schedule_redis_down_alert() -> None:
    """Programa el aviso de Redis caido si hay un bucle de eventos en ejecucion; fuera de el no hace nada."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    try:
        task = loop.create_task(_alert_redis_down())
    except Exception:
        logger.exception("No se pudo programar el aviso de Redis caido")
        return
    _pending_alerts.add(task)
    task.add_done_callback(_pending_alerts.discard)
