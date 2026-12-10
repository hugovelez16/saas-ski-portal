"""Preferencias push de un usuario en una empresa (issue #99). Ids en texto y fechas con zona UTC."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class PushPreferences:
    company_id: str
    user_id: str
    push_enabled: bool = False
    push_work_logs: bool = True
    push_broadcasts: bool = True
    quiet_hours: dict | None = None
    consent_at: datetime | None = None
    consent_revoked_at: datetime | None = None
