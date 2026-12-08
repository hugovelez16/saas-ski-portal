"""Puerto de persistencia de avisos de turno (issue #97)."""

from abc import ABC, abstractmethod
from datetime import datetime

from src.push.domain.entities.notification_event import NotificationEvent


class NotificationEventRepositoryPort(ABC):
    @abstractmethod
    async def add_all(self, events: list[NotificationEvent]) -> None:
        """Inserta los avisos y confirma la transaccion (el despacho los lee desde otra sesion)."""

    @abstractmethod
    async def get_by_id(self, event_id: str) -> NotificationEvent | None:
        """Aviso por id, o None si no existe."""

    @abstractmethod
    async def mark_status(self, event_id: str, status: str, at: datetime | None = None) -> None:
        """Fija el estado. Si `at` se indica, registra `sent_at`."""

    @abstractmethod
    async def increment_attempts(self, event_id: str) -> int:
        """Suma un intento fallido y devuelve el total."""

    @abstractmethod
    async def delete_older_than(self, cutoff: datetime, limit: int) -> int:
        """Borra como mucho `limit` avisos creados antes de `cutoff`. Devuelve cuantos borro."""
