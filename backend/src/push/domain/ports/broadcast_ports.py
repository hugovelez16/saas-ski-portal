"""Puertos de las difusiones del manager (issue #98, F3 push): destinatarios, limite por hora y guardia de modulo."""

from abc import ABC, abstractmethod


class BroadcastRecipientsPort(ABC):
    @abstractmethod
    async def active_member_ids(self, company_id: str) -> set[str]:
        """user_id de los miembros con membresia activa en la empresa."""


class BroadcastRateLimiterPort(ABC):
    @abstractmethod
    async def allow(self, company_id: str) -> bool:
        """Registra una difusion de la empresa y devuelve False si ya agoto su cuota de la hora."""


class PushModuleGuardPort(ABC):
    @abstractmethod
    async def company_has_push_module(self, company_id: str) -> bool:
        """True si la empresa tiene el modulo push_notifications vigente y activo (R-MOD-11, R-ACC-24)."""
