"""Helper de registro de auditoria.

Centraliza la creacion de entradas en `audit_logs` para que todos los escritores
usen los mismos nombres de accion y el mismo formato de valores.
"""

import json
from typing import Any

import models
from sqlalchemy.orm import Session

REASON_MAX_LENGTH = 500


class AuditAction:
    """Nombres de accion permitidos en el registro de auditoria."""

    COMPANY_CREATED = "company.created"
    COMPANY_UPDATED = "company.updated"
    COMPANY_SUSPENDED = "company.suspended"
    COMPANY_REACTIVATED = "company.reactivated"
    COMPANY_MANAGED_CHANGED = "company.managed_changed"
    COMPANY_DELETED = "company.deleted"
    COMPANY_TAX_CONFIG_CHANGED = "company.tax_config_changed"
    COMPANY_SETTINGS_CHANGED = "company.settings_changed"
    COMPANY_PLATFORM_SETTINGS_CHANGED = "company.platform_settings_changed"
    COMPANY_DEFINITIONS_CHANGED = "company.worklog_definitions_changed"
    COMPANY_PLAN_MONTHS_CHANGED = "company.plan_months_changed"
    NOTIFICATION_SETTINGS_UPDATED = "notification_settings.updated"
    NOTIFICATION_BROADCAST = "notification.broadcast"
    SUPPORT_REPORT_STATUS_CHANGED = "support_report.status_changed"
    MEMBER_ADDED = "member.added"
    MEMBER_INVITED = "member.invited"
    MEMBER_INVITATION_CANCELLED = "member.invitation_cancelled"
    MEMBER_DEACTIVATED = "member.deactivated"
    MEMBER_REACTIVATED = "member.reactivated"
    MEMBER_REMOVED = "member.removed"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    MEMBER_OVER_LIMIT_CONFIRMED = "member.over_limit_confirmed"
    MEMBER_RATES_CHANGED = "member.rates_changed"
    WORK_LOG_AMOUNT_RECALCULATED = "work_log.amount_recalculated"
    CALENDAR_FEED_TOKEN_CREATED = "calendar_feed.token_created"
    CALENDAR_FEED_TOKEN_REVOKED = "calendar_feed.token_revoked"
    USER_STATUS_CHANGED = "user.status_changed"
    USER_PLATFORM_ADMIN_GRANTED = "user.platform_admin_granted"
    USER_REGISTERED = "user.registered"
    USER_EMAIL_VERIFIED = "user.email_verified"
    USER_SESSIONS_VIEWED = "user.sessions_viewed"
    USER_SESSIONS_REVOKED = "user.sessions_revoked"
    IMPERSONATION_STARTED = "impersonation.started"
    IMPERSONATION_ENDED = "impersonation.ended"
    AUDIT_PURGED = "audit.purged"
    TWO_FA_RESET = "2fa_reset"


def _to_json_safe(value: Any) -> Any:
    """Convierte un valor a estructura JSON (UUID, fechas y similares pasan a string)."""
    if value is None:
        return None
    return json.loads(json.dumps(value, default=str))


def record_audit(
    db: Session,
    *,
    action: str,
    actor_id,
    company_id=None,
    target_user_id=None,
    old_value: dict | None = None,
    new_value: dict | None = None,
    reason: str | None = None,
    extra: dict | None = None,
) -> models.AuditLog:
    """Anade una entrada de auditoria a la sesion SIN hacer commit.

    El llamador es responsable de confirmar la transaccion junto con la operacion
    auditada, de forma que la entrada y el cambio se persistan o se descarten juntos.
    Los valores no serializables (UUID, fechas) se convierten a string.
    """
    row = models.AuditLog(
        action=action,
        actor_user_id=actor_id,
        company_id=company_id,
        target_user_id=target_user_id,
        old_value=_to_json_safe(old_value),
        new_value=_to_json_safe(new_value),
        reason=reason[:REASON_MAX_LENGTH] if reason is not None else None,
        extra_data=_to_json_safe(extra) if extra is not None else {},
    )
    db.add(row)
    return row
