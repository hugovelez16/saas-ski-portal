"""Puerto de persistencia de suscripciones Web Push."""

from abc import ABC, abstractmethod
from datetime import datetime

from src.push.domain.entities.push_subscription import PushSubscription


class PushSubscriptionRepositoryPort(ABC):
    @abstractmethod
    async def upsert(self, sub: PushSubscription) -> PushSubscription:
        """Inserta o actualiza por `endpoint` (unico). Reasigna el usuario, limpia `disabled_at` y conserva el id."""

    @abstractmethod
    async def list_by_user(self, user_id: str) -> list[PushSubscription]:
        """Todas las suscripciones del usuario, activas o deshabilitadas."""

    @abstractmethod
    async def list_active_by_user(self, user_id: str) -> list[PushSubscription]:
        """Suscripciones del usuario con `disabled_at` vacio."""

    @abstractmethod
    async def delete_owned(self, subscription_id: str, user_id: str) -> bool:
        """Borra la suscripcion solo si pertenece al usuario. Devuelve True si borro una fila."""

    @abstractmethod
    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        """Registra `last_success_at` tras un envio correcto."""

    @abstractmethod
    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        """Deshabilita la suscripcion (`disabled_at`) tras un 404/410 del servicio push."""
