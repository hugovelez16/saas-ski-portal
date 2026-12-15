"""Caso de uso: leer las preferencias de avisos de plataforma del PA (issue #467).

Sin fila devuelve los valores por defecto sin crearla: push apagado, categorias y correo operativo activos.
"""

from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
from src.push.domain.ports.admin_notification_preferences_repository_port import (
    AdminNotificationPreferencesRepositoryPort,
)


class GetAdminNotificationPreferencesUseCase:
    def __init__(self, *, preferences: AdminNotificationPreferencesRepositoryPort):
        self._preferences = preferences

    async def execute(self, *, user_id: str) -> AdminNotificationPreferences:
        user_id = str(user_id)
        found = await self._preferences.get(user_id)
        if found is not None:
            return found
        return AdminNotificationPreferences(user_id=user_id)
