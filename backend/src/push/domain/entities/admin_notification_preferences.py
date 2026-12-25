"""Preferencias de avisos de plataforma de un administrador de plataforma (PA), issue #467. Una fila por usuario."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class AdminNotificationPreferences:
    user_id: str
    push_enabled: bool = False
    push_support_reports: bool = True
    push_registrations: bool = True
    push_operational_alerts: bool = True
    email_support_reports: bool = True
    email_operational_alerts: bool = True
    quiet_hours: dict | None = None
    consent_at: datetime | None = None
    consent_revoked_at: datetime | None = None
