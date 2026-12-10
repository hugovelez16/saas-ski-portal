"""Puerto de limite de reportes de soporte por usuario."""

from abc import ABC, abstractmethod


class SupportRateLimiterPort(ABC):
    @abstractmethod
    async def allow(self, user_id: str) -> bool:
        """Registra un intento del usuario y devuelve False si ya agoto su cuota de la ventana."""
