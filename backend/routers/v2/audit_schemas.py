"""Esquemas de v2 de la consulta y purga de auditoria (`/admin/audit-logs...`), en snake_case (ADR-0008)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from routers.v2.base_schemas import V2Model


class AuditLogItemOut(V2Model):
    id: UUID
    action: str
    created_at: datetime
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    company_id: UUID | None = None
    target_user_id: UUID | None = None
    target_email: str | None = None
    old_value: dict[str, Any] | None = None
    new_value: dict[str, Any] | None = None
    reason: str | None = None
    extra_data: dict[str, Any] | None = None


class AuditLogPageOut(V2Model):
    total: int
    items: list[AuditLogItemOut]


class AuditLogPurgePreviewOut(V2Model):
    before: datetime
    count: int


class AuditLogPurgeIn(V2Model):
    before: datetime
    reason: str | None = Field(None, max_length=500)


class AuditLogPurgeOut(V2Model):
    before: datetime
    deleted_count: int
    audit_log_id: UUID
