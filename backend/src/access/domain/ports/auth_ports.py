"""Puertos de autenticacion: tokens JWT, lista negra, TOTP, tokens de reset y bypass de desarrollo."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.access.domain.entities.user import User


@dataclass(frozen=True)
class RefreshTokenPayload:
    user_id: str
    scope: Optional[str]
    company_id: Optional[str]
    view_as: Optional[str]


class TokenServicePort(ABC):
    @abstractmethod
    def create_provisional_2fa_token(self, user_id: str, *, expires_minutes: int = 5) -> str:
        """Emite un access token provisional con scope `2fa_pending`."""

    @abstractmethod
    def generate_user_tokens(
        self,
        user_id: str,
        *,
        company_id: Optional[str] = None,
        scope: Optional[str] = None,
        force_none: bool = False,
        view_as: Optional[str] = None,
    ) -> tuple[str, str]:
        """Genera el par (access_token, refresh_token) resolviendo la empresa activa."""

    @abstractmethod
    def decode_refresh_token(self, refresh_token: str) -> Optional[RefreshTokenPayload]:
        """Valida firma, caducidad y tipo='refresh'. Devuelve None si es invalido."""

    @abstractmethod
    def create_impersonation_tokens(
        self,
        *,
        target_user_id: str,
        admin_user_id: str,
        company_id: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        resolve_company: bool = True,
    ) -> tuple[str, str, int]:
        """Emite (access_token, refresh_token, access_max_age) de suplantacion (scope='impersonated')."""

    @abstractmethod
    def extract_impersonation_ids(self, tokens: Sequence[Optional[str]]) -> Optional[tuple[str, str]]:
        """Extrae (admin_user_id, target_user_id) de un token de suplantacion firmado (sin exigir exp)."""

    @abstractmethod
    def access_token_max_age_seconds(self) -> int:
        pass

    @abstractmethod
    def refresh_token_max_age_seconds(self) -> int:
        pass

    @abstractmethod
    def extract_session_owner_id(self, access_token: Optional[str], refresh_token: Optional[str]) -> Optional[str]:
        """Devuelve el sub comun de un par access/refresh de sesion normal, o None si no son validos o no coinciden.

        La caducidad del access no se exige porque el refresh la renueva.
        """


class TokenBlacklistPort(ABC):
    @abstractmethod
    def blacklist_access_token(self, token: str, *, min_ttl: int = 0) -> None:
        """Registra el jti del token firmado (access o refresh).

        Con `min_ttl == 0` solo registra tokens no caducados, hasta su expiracion. Con `min_ttl > 0` tambien registra
        tokens ya caducados y los mantiene en la lista negra durante al menos `min_ttl` segundos.
        """

    @abstractmethod
    def is_blacklisted(self, token: str) -> bool:
        """True si el jti del token (firma valida, aunque haya caducado) esta en la lista negra."""


class TotpServicePort(ABC):
    @abstractmethod
    def generate_secret(self) -> str:
        pass

    @abstractmethod
    def encrypt_secret(self, secret: str) -> str:
        pass

    @abstractmethod
    def get_provisioning_uri(self, secret: str, email: str) -> str:
        pass

    @abstractmethod
    def verify_protected(self, user_id: str, encrypted_secret: str, code: str) -> bool:
        """Verifica el codigo TOTP con limite de intentos (429) y anti-replay (503 si Redis falla)."""


class ResetTokenPort(ABC):
    @abstractmethod
    def create_token(self, email: str) -> str:
        pass

    @abstractmethod
    def verify_token(self, token: str) -> Optional[str]:
        pass

    @abstractmethod
    def consume_token(self, token: str) -> bool:
        """Reclama el token de forma atomica; True solo la primera vez."""
        pass

    @abstractmethod
    def release_token(self, token: str) -> None:
        """Libera el reclamo del token para que pueda reintentarse tras un fallo posterior."""


class DevAuthPort(ABC):
    @abstractmethod
    def is_dev_mode(self) -> bool:
        pass

    @abstractmethod
    def dev_admin_email(self) -> str:
        pass

    @abstractmethod
    def ensure_dev_admin_user(self) -> User:
        pass


class EmailVerificationMailerPort(ABC):
    @abstractmethod
    async def send_verification(self, *, email: str, first_name: str, token: str) -> None:
        """Envia el correo de verificacion con el enlace de un solo uso."""
