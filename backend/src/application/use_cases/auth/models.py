"""DTOs de salida de los casos de uso de autenticacion."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AuthTokensResult:
    access_token: str
    refresh_token: Optional[str]
    requires_2fa: bool
    access_max_age: int
    refresh_max_age: Optional[int] = None


@dataclass(frozen=True)
class TwoFactorSetupResult:
    secret: str
    qr_code_uri: str


@dataclass(frozen=True)
class DevStatusResult:
    dev_bypass: bool
    email: Optional[str]
