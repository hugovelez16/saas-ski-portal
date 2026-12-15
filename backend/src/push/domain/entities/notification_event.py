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

# Avisos de plataforma para el administrador (PA), #467. company_id es None en estos avisos.
KIND_PA_SUPPORT_REPORT_CREATED = "pa_support_report_created"
KIND_PA_USER_REGISTERED = "pa_user_registered"
KIND_PA_REGISTER_DISPOSABLE_BLOCKED = "pa_register_disposable_blocked"
KIND_PA_REGISTER_RATE_LIMITED = "pa_register_rate_limited"
KIND_PA_VERIFY_EMAIL_ABUSE = "pa_verify_email_abuse"
KIND_PA_VERIFICATION_EMAIL_FAILED = "pa_verification_email_failed"
KIND_PA_REDIS_UNAVAILABLE = "pa_redis_unavailable"
KIND_PA_COMPANY_PUSH_FAILURES = "pa_company_push_failures"
KIND_PA_NOTIFICATION_QUEUE_BACKLOG = "pa_notification_queue_backlog"
KIND_PA_PUSH_LOOP_FAILING = "pa_push_loop_failing"
PA_KINDS = (
    KIND_PA_SUPPORT_REPORT_CREATED,
    KIND_PA_USER_REGISTERED,
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
    KIND_PA_VERIFICATION_EMAIL_FAILED,
    KIND_PA_REDIS_UNAVAILABLE,
    KIND_PA_COMPANY_PUSH_FAILURES,
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG,
    KIND_PA_PUSH_LOOP_FAILING,
)

STATUS_PENDING = "pendiente"
STATUS_SENT = "enviado"
STATUS_FAILED = "fallido"
STATUS_DISCARDED = "descartado"
STATUSES = (STATUS_PENDING, STATUS_SENT, STATUS_FAILED, STATUS_DISCARDED)


@dataclass
class NotificationEvent:
    id: str
    company_id: str | None  # None = aviso de plataforma para el PA (#467)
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
