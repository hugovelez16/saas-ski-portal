"""Esquemas de v2 de las preferencias push del usuario en una empresa, en snake_case (ADR-0008). Issue #99.

El cuerpo no admite `user_id` (extra="forbid"): el destinatario sale del token. Las horas de silencio se validan
por formato en el esquema y por reglas de dominio (zona conocida, inicio distinto del fin) en el caso de uso.
"""

from datetime import datetime

from pydantic import ConfigDict, Field
from src.push.domain.entities.push_preferences import PushPreferences

from routers.v2.base_schemas import V2Model


class QuietHoursIn(V2Model):
    model_config = ConfigDict(extra="forbid")

    start: str = Field(max_length=5)
    end: str = Field(max_length=5)
    timezone: str = Field(max_length=64)


class PushPreferencesIn(V2Model):
    model_config = ConfigDict(extra="forbid")

    push_enabled: bool
    push_work_logs: bool
    push_broadcasts: bool
    quiet_hours: QuietHoursIn | None = None


class PushPreferencesOut(V2Model):
    push_enabled: bool
    push_work_logs: bool
    push_broadcasts: bool
    quiet_hours: QuietHoursIn | None = None
    consent_at: datetime | None = None
    consent_revoked_at: datetime | None = None


def push_preferences_out(preferences: PushPreferences) -> PushPreferencesOut:
    return PushPreferencesOut(
        push_enabled=preferences.push_enabled,
        push_work_logs=preferences.push_work_logs,
        push_broadcasts=preferences.push_broadcasts,
        quiet_hours=QuietHoursIn(**preferences.quiet_hours) if preferences.quiet_hours else None,
        consent_at=preferences.consent_at,
        consent_revoked_at=preferences.consent_revoked_at,
    )
