"""Aviso de turno tal como lo maneja el dominio (ids en texto, fechas con zona UTC)."""

from dataclasses import dataclass
from datetime import datetime

KIND_WORK_LOG_ASSIGNED = "work_log_assigned"
KIND_WORK_LOG_CHANGED = "work_log_changed"
KIND_WORK_LOG_CANCELLED = "work_log_cancelled"
KIND_BROADCAST = "broadcast"
KIND_WORK_LOG_REMINDER = "work_log_reminder"
KINDS = (
    KIND_WORK_LOG_ASSIGNED,
    KIND_WORK_LOG_CHANGED,
    KIND_WORK_LOG_CANCELLED,
    KIND_BROADCAST,
    KIND_WORK_LOG_REMINDER,
)

STATUS_PENDING = "pendiente"
STATUS_SENT = "enviado"
STATUS_FAILED = "fallido"
STATUS_DISCARDED = "descartado"
STATUSES = (STATUS_PENDING, STATUS_SENT, STATUS_FAILED, STATUS_DISCARDED)


@dataclass
class NotificationEvent:
    id: str
    company_id: str
    kind: str
    target_user_id: str
    title: str
    body: str
    url: str
    created_by: str | None
    created_at: datetime
    sent_at: datetime | None
    status: str
    attempts: int
    deliver_after: datetime | None = None
    expires_at: datetime | None = None
