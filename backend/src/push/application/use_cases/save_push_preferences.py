"""Caso de uso: guardar las preferencias push del usuario de la membresia (issue #99).

El destinatario lo fija quien llama (el usuario del token), nunca el cuerpo de la peticion. Al pasar push_enabled de
falso a verdadero se fija consent_at (nuevo consentimiento) y consent_revoked_at se conserva como ultimo dato de
baja; al pasar de verdadero a falso se fija consent_revoked_at y consent_at se conserva. Las horas de silencio se validan antes de tocar la BD.
"""

from collections.abc import Callable
from datetime import datetime

from src.push.domain.entities.push_preferences import PushPreferences
from src.push.domain.notification_policy import validate_quiet_hours
from src.push.domain.ports.push_preferences_repository_port import PushPreferencesRepositoryPort


class SavePushPreferencesUseCase:
    def __init__(self, *, preferences: PushPreferencesRepositoryPort, now: Callable[[], datetime]):
        self._preferences = preferences
        self._now = now

    async def execute(
        self,
        *,
        company_id: str,
        user_id: str,
        push_enabled: bool,
        push_work_logs: bool,
        push_broadcasts: bool,
        quiet_hours: dict | None,
    ) -> PushPreferences:
        validate_quiet_hours(quiet_hours)
        company_id = str(company_id)
        user_id = str(user_id)
        now = self._now()
        current = await self._preferences.get(company_id, user_id)
        was_enabled = current.push_enabled if current is not None else False

        consent_at = current.consent_at if current is not None else None
        consent_revoked_at = current.consent_revoked_at if current is not None else None
        if push_enabled and not was_enabled:
            consent_at = now
        elif was_enabled and not push_enabled:
            consent_revoked_at = now

        return await self._preferences.save(
            PushPreferences(
                company_id=company_id,
                user_id=user_id,
                push_enabled=push_enabled,
                push_work_logs=push_work_logs,
                push_broadcasts=push_broadcasts,
                quiet_hours=quiet_hours,
                consent_at=consent_at,
                consent_revoked_at=consent_revoked_at,
            )
        )
