"""Puerto del proveedor de identidad OAuth (Google, #202): inicio del flujo e intercambio del codigo."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GoogleIdentity:
    """Datos de identidad que devuelve Google tras el intercambio del codigo de autorizacion."""

    subject: str
    email: str
    email_verified: bool
    first_name: str
    last_name: str


class OAuthProviderError(Exception):
    """Fallo al hablar con el proveedor OAuth (red, codigo invalido, respuesta inesperada o configuracion ausente)."""


class GoogleOAuthProviderPort(ABC):
    @abstractmethod
    def is_configured(self) -> bool:
        """True si el entorno tiene client id, client secret y redirect URI de Google."""

    @abstractmethod
    def authorization_url(self, *, state: str) -> str:
        """Construye la URL de autorizacion de Google con el `state` anti-CSRF indicado."""

    @abstractmethod
    async def fetch_identity(self, *, code: str) -> GoogleIdentity:
        """Canjea el codigo de autorizacion y devuelve la identidad. Lanza OAuthProviderError ante cualquier fallo."""
