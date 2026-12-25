"""Esquemas de v2 de las preferencias de avisos de plataforma del administrador de plataforma, en snake_case (ADR-0008).
Issue #467.

El cuerpo no admite `user_id` ni campos extra (extra="forbid"): el destinatario sale del token. Las horas de silencio
reutilizan el formato de las preferencias push de empresa y se validan en el caso de uso.
"""

from datetime import datetime

from pydantic import ConfigDict
from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences

from routers.v2.base_schemas import V2Model
from routers.v2.push_preferences_schemas import QuietHoursIn


class AdminNotificationPreferencesIn(V2Model):
    model_config = ConfigDict(extra="forbid")

    push_enabled: bool
    push_support_reports: bool
    push_registrations: bool
    push_operational_alerts: bool
    email_support_reports: bool
    email_operational_alerts: bool
    quiet_hours: QuietHoursIn | None = None


class AdminNotificationPreferencesOut(V2Model):
    push_enabled: bool
    push_support_reports: bool
    push_registrations: bool
    push_operational_alerts: bool
    email_support_reports: bool
    email_operational_alerts: bool
    quiet_hours: QuietHoursIn | None = None
    consent_at: datetime | None = None
    consent_revoked_at: datetime | None = None


def admin_notification_preferences_out(
    preferences: AdminNotificationPreferences,
) -> AdminNotificationPreferencesOut:
    return AdminNotificationPreferencesOut(
        push_enabled=preferences.push_enabled,
        push_support_reports=preferences.push_support_reports,
        push_registrations=preferences.push_registrations,
        push_operational_alerts=preferences.push_operational_alerts,
        email_support_reports=preferences.email_support_reports,
        email_operational_alerts=preferences.email_operational_alerts,
        quiet_hours=QuietHoursIn(**preferences.quiet_hours) if preferences.quiet_hours else None,
        consent_at=preferences.consent_at,
        consent_revoked_at=preferences.consent_revoked_at,
    )
