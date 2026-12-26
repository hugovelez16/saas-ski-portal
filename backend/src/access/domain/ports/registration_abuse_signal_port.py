"""Puerto de senales de abuso del registro publico hacia el aviso al PA (issue #470). Nunca debe lanzar."""

from abc import ABC, abstractmethod


class RegistrationAbuseSignalPort(ABC):
    @abstractmethod
    async def disposable_blocked(self) -> None:
        """Se rechazo un correo de dominio desechable en registro o reenvio (R-ACC-92)."""

    @abstractmethod
    async def rate_limited(self) -> None:
        """Se rechazo un intento por el limite por correo (R-ACC-90, 429)."""

    @abstractmethod
    async def verification_failed(self) -> None:
        """Se rechazo un token de verificacion invalido o caducado (R-ACC-85, 400)."""
