"""Avisos operativos al administrador de plataforma (#471): evaluacion del bucle de avisos, Redis, fallos push por
empresa y cola acumulada.

Cada regla corre dentro de su propio try/except: una regla rota no impide las demas y ninguna excepcion sale de
`evaluate_operational_alerts`. El cooldown de 30 min por tipo se consulta en BD (sobrevive a reinicios y a Redis
caido); el cooldown de 60 min por empresa y los contadores de fallos consecutivos viven en memoria del proceso.

No importa `background_tasks_queue` (evita un ciclo): devuelve los ids creados y quien llama los despacha.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import database
import models
import redis_config
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.push.application.use_cases.enqueue_platform_admin_notification import EnqueuePlatformAdminNotificationUseCase
from src.push.domain.admin_notification_policy import (
    COMPANY_FAILURE_ALERT_COOLDOWN_MINUTES,
    COMPANY_FAILURE_CHECK_MINUTES,
    COMPANY_FAILURE_WINDOW_MINUTES,
    LOOP_FAILURES_THRESHOLD,
    OPERATIONAL_ALERT_COOLDOWN_MINUTES,
    QUEUE_OVERDUE_MINUTES,
    QUEUE_SEVERE_MINUTES,
    REDIS_FAILURES_THRESHOLD,
    company_push_failures_exceeded,
    queue_backlog_exceeded,
)
from src.push.domain.entities.notification_event import (
    KIND_PA_COMPANY_PUSH_FAILURES,
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG,
    KIND_PA_PUSH_LOOP_FAILING,
    KIND_PA_REDIS_UNAVAILABLE,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
)
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients

logger = logging.getLogger(__name__)


class _IdsQueue(NotificationQueuePort):
    """Cola que solo recoge los ids creados; el despacho lo hace quien llama."""

    def __init__(self) -> None:
        self.ids: list[str] = []

    def enqueue(self, event_ids: list[str]) -> None:
        self.ids.extend(event_ids)


class _OperationalAlertState:
    def __init__(self) -> None:
        self.loop_failures = 0
        self.redis_failures = 0
        self.company_checked_at: datetime | None = None
        self.company_alerted_at: dict[str, datetime] = {}


_state = _OperationalAlertState()


def reset_operational_alert_state() -> None:
    """Borra contadores y cooldowns en memoria (tests y reinicios controlados)."""
    global _state
    _state = _OperationalAlertState()


def platform_alert_in_cooldown(db: Session, kind: str, now: datetime) -> bool:
    """True si ya hay un aviso de plataforma (company_id NULL) de este tipo en los ultimos 30 min."""
    since = now - timedelta(minutes=OPERATIONAL_ALERT_COOLDOWN_MINUTES)
    return (
        db.query(models.NotificationEvent.id)
        .filter(
            models.NotificationEvent.kind == kind,
            models.NotificationEvent.company_id.is_(None),
            models.NotificationEvent.created_at >= since,
        )
        .first()
        is not None
    )


async def _create_platform_alert(
    db: Session, *, kind: str, count: int | None, now: datetime, queue: NotificationQueuePort
) -> list[str]:
    """Crea un aviso por PA activo sin mirar cooldown. Devuelve los ids creados."""
    use_case = EnqueuePlatformAdminNotificationUseCase(
        recipients=SqlAlchemyPlatformAdminRecipients(db),
        events=SqlAlchemyNotificationEventRepository(db),
        queue=queue,
        now=lambda: now,
    )
    return await use_case.execute(kind=kind, count=count)


async def emit_platform_alert(
    db: Session,
    *,
    kind: str,
    count: int | None,
    now: datetime,
    queue: NotificationQueuePort | None = None,
) -> list[str]:
    """Crea los avisos de un tipo salvo que ya haya uno en cooldown (30 min, consultado en BD)."""
    if platform_alert_in_cooldown(db, kind, now):
        return []
    return await _create_platform_alert(db, kind=kind, count=count, now=now, queue=queue or _IdsQueue())


async def _rule_loop(db: Session, now: datetime) -> list[str]:
    if _state.loop_failures < LOOP_FAILURES_THRESHOLD:
        return []
    return await emit_platform_alert(db, kind=KIND_PA_PUSH_LOOP_FAILING, count=None, now=now)


async def _rule_redis(db: Session, now: datetime) -> list[str]:
    if _state.redis_failures < REDIS_FAILURES_THRESHOLD:
        return []
    return await emit_platform_alert(db, kind=KIND_PA_REDIS_UNAVAILABLE, count=None, now=now)


async def _rule_company_failures(db: Session, now: datetime) -> list[str]:
    checked = _state.company_checked_at
    if checked is not None and now - checked < timedelta(minutes=COMPANY_FAILURE_CHECK_MINUTES):
        return []
    _state.company_checked_at = now
    since = now - timedelta(minutes=COMPANY_FAILURE_WINDOW_MINUTES)
    rows = (
        db.query(
            models.NotificationEvent.company_id,
            models.NotificationEvent.status,
            func.count(models.NotificationEvent.id),
        )
        .filter(
            models.NotificationEvent.company_id.isnot(None),
            models.NotificationEvent.status.in_([STATUS_SENT, STATUS_FAILED]),
            models.NotificationEvent.created_at >= since,
        )
        .group_by(models.NotificationEvent.company_id, models.NotificationEvent.status)
        .all()
    )
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {STATUS_SENT: 0, STATUS_FAILED: 0})
    for company_id, status, total in rows:
        totals[str(company_id)][status] = total

    created: list[str] = []
    for company_key, counts in totals.items():
        sent, failed = counts[STATUS_SENT], counts[STATUS_FAILED]
        if not company_push_failures_exceeded(sent, failed):
            continue
        last = _state.company_alerted_at.get(company_key)
        if last is not None and now - last < timedelta(minutes=COMPANY_FAILURE_ALERT_COOLDOWN_MINUTES):
            continue
        ids = await _create_platform_alert(
            db, kind=KIND_PA_COMPANY_PUSH_FAILURES, count=failed, now=now, queue=_IdsQueue()
        )
        if ids:
            _state.company_alerted_at[company_key] = now
            created.extend(ids)
    return created


async def _rule_queue_backlog(db: Session, now: datetime) -> list[str]:
    due_at = func.coalesce(models.NotificationEvent.deliver_after, models.NotificationEvent.created_at)
    pending = db.query(models.NotificationEvent.id).filter(models.NotificationEvent.status == STATUS_PENDING)
    overdue = pending.filter(due_at <= now - timedelta(minutes=QUEUE_OVERDUE_MINUTES)).count()
    severely_overdue = pending.filter(due_at < now - timedelta(minutes=QUEUE_SEVERE_MINUTES)).count()
    if not queue_backlog_exceeded(overdue, severely_overdue):
        return []
    return await emit_platform_alert(db, kind=KIND_PA_NOTIFICATION_QUEUE_BACKLOG, count=overdue, now=now)


_RULES: tuple[tuple[str, Callable[[Session, datetime], Awaitable[list[str]]]], ...] = (
    ("bucle", _rule_loop),
    ("redis", _rule_redis),
    ("fallos_empresa", _rule_company_failures),
    ("cola", _rule_queue_backlog),
)


async def _run_rule(db: Session, name: str, rule, now: datetime) -> list[str]:
    try:
        return await rule(db, now)
    except Exception:
        logger.exception("Fallo la regla de aviso operativo %s", name)
        try:
            db.rollback()
        except Exception:
            logger.exception("No se pudo revertir la sesion de avisos operativos")
        return []


async def _redis_reachable() -> bool:
    try:
        return bool(await asyncio.to_thread(redis_config.redis_manager.ping))
    except Exception:
        logger.exception("Fallo la comprobacion de Redis para avisos operativos")
        return False


async def evaluate_operational_alerts(*, cycle_failed: bool, now: datetime | None = None) -> list[str]:
    """Evalua las reglas de #471 y devuelve los ids de los avisos creados (para que quien llama los despache).

    `cycle_failed` indica si el ciclo actual del bucle de avisos fallo en algun paso. Nunca lanza excepcion.
    """
    current = now if now is not None else datetime.now(UTC)
    _state.loop_failures = _state.loop_failures + 1 if cycle_failed else 0
    redis_ok = await _redis_reachable()
    _state.redis_failures = 0 if redis_ok else _state.redis_failures + 1

    try:
        db = database.SessionLocal()
    except Exception:
        logger.exception("No se pudo abrir la sesion de avisos operativos")
        return []
    created: list[str] = []
    try:
        for name, rule in _RULES:
            created.extend(await _run_rule(db, name, rule, current))
    finally:
        db.close()
    return created
