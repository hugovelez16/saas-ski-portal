"""Caso de uso: leer las preferencias push del usuario de la membresia (issue #99).

Sin fila devuelve los valores por defecto sin crearla: push apagado, avisos de turno y difusiones activos.
"""

from src.push.domain.entities.push_preferences import PushPreferences
from src.push.domain.ports.push_preferences_repository_port import PushPreferencesRepositoryPort


class GetPushPreferencesUseCase:
    def __init__(self, preferences: PushPreferencesRepositoryPort):
        self._preferences = preferences

    async def execute(self, *, company_id: str, user_id: str) -> PushPreferences:
        company_id = str(company_id)
        user_id = str(user_id)
        found = await self._preferences.get(company_id, user_id)
        if found is not None:
            return found
        return PushPreferences(company_id=company_id, user_id=user_id)
