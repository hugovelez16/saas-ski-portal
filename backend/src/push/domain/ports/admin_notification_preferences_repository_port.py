"""Puerto de las preferencias de avisos de plataforma del PA (issue #467)."""

from abc import ABC, abstractmethod

from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences


class AdminNotificationPreferencesRepositoryPort(ABC):
    @abstractmethod
    async def get(self, user_id: str) -> AdminNotificationPreferences | None:
        """Preferencias del PA, o None si no existe fila (push apagado por defecto)."""

    @abstractmethod
    async def save(self, preferences: AdminNotificationPreferences) -> AdminNotificationPreferences:
        """Inserta o actualiza la fila del PA y confirma la transaccion."""
