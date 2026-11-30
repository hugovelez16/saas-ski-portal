"""
Entidades de dominio de suscripciones de empresa a modulos (R-MOD-11, #229).

`LIVE_SUBSCRIPTION_STATUSES` es la unica fuente de la vigencia por estado: el repositorio la usa para su filtro SQL.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Optional

from src.module.domain.entities.app_module import AppModule

LIVE_SUBSCRIPTION_STATUSES = ("active", "trial")
SUBSCRIPTION_STATUSES = ("active", "trial", "cancelled", "expired")


@dataclass
class ModuleSubscription:
    id: Any
    module_id: Any
    company_id: Any
    status: str
    expires_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @staticmethod
    def is_live_status(status: str) -> bool:
        return status in LIVE_SUBSCRIPTION_STATUSES

    def is_live(self, now: datetime) -> bool:
        """R-MOD-11: vigente si el estado es active/trial y no ha vencido (sin expires_at o expires_at > now)."""
        if not self.is_live_status(self.status):
            return False
        if self.expires_at is None:
            return True
        expires = self.expires_at if self.expires_at.tzinfo else self.expires_at.replace(tzinfo=UTC)
        return expires > now


@dataclass
class SubscriptionCompany:
    id: Any
    name: str
    is_active: bool = True


@dataclass
class SubscriptionView:
    """Suscripcion con su modulo y su empresa embebidos (para listados y respuestas)."""

    subscription: ModuleSubscription
    module: Optional[AppModule] = None
    company: Optional[SubscriptionCompany] = None
