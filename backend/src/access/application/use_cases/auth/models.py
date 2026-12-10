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


@dataclass(frozen=True)
class ImpersonationResult:
    tokens: AuthTokensResult
    backup_access_token: Optional[str] = None
    backup_refresh_token: Optional[str] = None
    backup_access_max_age: int = 0
    backup_refresh_max_age: int = 0


@dataclass(frozen=True)
class StopImpersonationResult:
    restored: bool
    message: str
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    access_max_age: int = 0
    refresh_max_age: int = 0


@dataclass(frozen=True)
class VerificationEmailTask:
    user_id: str
    email: str
    first_name: str
    token: str


@dataclass(frozen=True)
class PasswordResetEmailTask:
    user_id: str
    email: str
