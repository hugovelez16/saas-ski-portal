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

    @abstractmethod
    async def defer(self, event_id: str, deliver_after: datetime) -> None:
        """Aplaza el envio hasta `deliver_after`; el aviso sigue pendiente (horas de silencio, #99)."""

    @abstractmethod
    async def list_due_pending_ids(self, now: datetime, limit: int) -> list[str]:
        """Ids de avisos pendientes que toca despachar, mas antiguos primero (como mucho `limit`).

        Incluye los aplazados con `deliver_after` <= now y los huerfanos (sin `deliver_after`) con `created_at` <=
        now - ORPHAN_GRACE_MINUTES (#531). El orden es coalesce(deliver_after, created_at).
        """

    @abstractmethod
    async def rollback(self) -> None:
        """Revierte la transaccion no confirmada de la sesion (tras una excepcion al despachar un aviso, #531)."""

    @abstractmethod
    async def reminder_exists(self, company_id: str, user_id: str, expires_at: datetime) -> bool:
        """True si ya existe un recordatorio de turno de ese usuario y empresa con ese `expires_at` (#99)."""
