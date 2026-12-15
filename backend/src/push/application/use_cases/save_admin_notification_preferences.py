"""Caso de uso: guardar las preferencias de avisos de plataforma del PA (issue #467).

El destinatario lo fija quien llama (el usuario del token), nunca el cuerpo de la peticion. Las horas de silencio se
validan antes de tocar la BD. El consentimiento sigue la misma regla que SavePushPreferencesUseCase (#99): de
apagado a encendido fija consent_at; de encendido a apagado fija consent_revoked_at; sin cambio conserva ambos.
"""

from collections.abc import Callable
from datetime import datetime

from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
from src.push.domain.notification_policy import validate_quiet_hours
from src.push.domain.ports.admin_notification_preferences_repository_port import (
    AdminNotificationPreferencesRepositoryPort,
)


class SaveAdminNotificationPreferencesUseCase:
    def __init__(self, *, preferences: AdminNotificationPreferencesRepositoryPort, now: Callable[[], datetime]):
        self._preferences = preferences
        self._now = now

    async def execute(
        self,
        *,
        user_id: str,
        push_enabled: bool,
        push_support_reports: bool,
        push_registrations: bool,
        push_operational_alerts: bool,
        email_support_reports: bool,
        email_operational_alerts: bool,
        quiet_hours: dict | None,
    ) -> AdminNotificationPreferences:
        validate_quiet_hours(quiet_hours)
        user_id = str(user_id)
        now = self._now()
        current = await self._preferences.get(user_id)
        was_enabled = current.push_enabled if current is not None else False

        consent_at = current.consent_at if current is not None else None
        consent_revoked_at = current.consent_revoked_at if current is not None else None
        if push_enabled and not was_enabled:
            consent_at = now
        elif was_enabled and not push_enabled:
            consent_revoked_at = now

        return await self._preferences.save(
            AdminNotificationPreferences(
                user_id=user_id,
                push_enabled=push_enabled,
                push_support_reports=push_support_reports,
                push_registrations=push_registrations,
                push_operational_alerts=push_operational_alerts,
                email_support_reports=email_support_reports,
                email_operational_alerts=email_operational_alerts,
                quiet_hours=quiet_hours,
                consent_at=consent_at,
                consent_revoked_at=consent_revoked_at,
            )
        )
