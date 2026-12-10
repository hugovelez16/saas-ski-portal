"""Puerto de las preferencias push por usuario y empresa (issue #99)."""

from abc import ABC, abstractmethod

from src.push.domain.entities.push_preferences import PushPreferences


class PushPreferencesRepositoryPort(ABC):
    @abstractmethod
    async def get(self, company_id: str, user_id: str) -> PushPreferences | None:
        """Preferencias de la membresia, o None si no existe fila (push apagado por defecto)."""

    @abstractmethod
    async def save(self, preferences: PushPreferences) -> PushPreferences:
        """Inserta o actualiza la fila de la membresia y confirma la transaccion."""
