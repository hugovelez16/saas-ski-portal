"""Ajustes de avisos de turno de una empresa (issue #97), ids en texto y fechas con zona UTC."""

from dataclasses import dataclass, field
from datetime import datetime

from src.push.domain.notification_policy import MODE_MANUAL


@dataclass
class CompanyNotificationSettings:
    company_id: str
    mode: str = MODE_MANUAL
    email_fallback: bool = False
    templates: dict = field(default_factory=dict)
    updated_by: str | None = None
    updated_at: datetime | None = None
