"""Entrada de auditoria tal como la devuelve la consulta de plataforma."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class AuditLogEntry:
    id: UUID
    action: str
    created_at: datetime
    actor_user_id: UUID | None
    actor_email: str | None
    company_id: UUID | None
    target_user_id: UUID | None
    target_email: str | None
    old_value: dict | None
    new_value: dict | None
    reason: str | None
    extra_data: dict | None
