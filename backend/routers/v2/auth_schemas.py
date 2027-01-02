"""Esquemas de v2 de autenticacion (`/api/v2/auth/...`), en snake_case (ADR-0008)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from contracts import validate_allowed_email_domain
from pydantic import ConfigDict, EmailStr, Field, field_validator
from src.shared.domain.control_chars import has_control_chars

from routers.v2.base_schemas import V2Model

MSG_REGISTER_ACCEPTED = "Si el correo es valido y no estaba registrado, te hemos enviado un enlace de confirmacion."
MSG_EMAIL_VERIFIED = "Correo verificado correctamente. Ya puedes iniciar sesion."
MSG_RESEND_ACCEPTED = "Si el correo esta pendiente de verificacion, hemos enviado un nuevo enlace."


class MessageOut(V2Model):
    message: str


class RegisterIn(V2Model):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def _validate_email_domain(cls, value: EmailStr) -> str:
        return validate_allowed_email_domain(str(value))

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_non_empty_name(cls, value: str) -> str:
        if has_control_chars(value):
            raise ValueError("El campo no admite caracteres de control")
        clean = value.strip()
        if not clean:
            raise ValueError("El campo no puede estar vacio")
        return clean


class VerifyEmailIn(V2Model):
    token: str = Field(..., min_length=1, max_length=512)


class ResendVerificationIn(V2Model):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _validate_email_domain(cls, value: EmailStr) -> str:
        return validate_allowed_email_domain(str(value))


class TokenOut(V2Model):
    access_token: str
    token_type: str
    requires_2fa: bool = False


class RefreshTokenOut(V2Model):
    access_token: str
    token_type: str


class DevStatusOut(V2Model):
    dev_bypass: bool
    email: str | None = None


class VerifyTwoFactorIn(V2Model):
    code: str
    company_id: UUID | None = None


class TwoFactorSetupOut(V2Model):
    secret: str
    qr_code_uri: str


class TwoFactorCodeIn(V2Model):
    code: str


class SessionOut(V2Model):
    id: UUID
    device_name: str | None = None
    ip_address: str | None = None
    is_active: bool
    last_active: datetime
    created_at: datetime


class ForgotPasswordIn(V2Model):
    email: EmailStr


class ResetPasswordIn(V2Model):
    token: str
    new_password: str


class SwitchScopeIn(V2Model):
    model_config = ConfigDict(extra="forbid")

    company_id: UUID | None = None


def session_out(session: Any) -> SessionOut:
    return SessionOut(
        id=session.id,
        device_name=session.device_name,
        ip_address=session.ip_address,
        is_active=session.is_active,
        last_active=session.last_active,
        created_at=session.created_at,
    )


class AdminSessionOut(SessionOut):
    """Sesion vista por administracion de plataforma (#745): incluye la fecha de revocacion."""

    revoked_at: datetime | None = None


def admin_session_out(session: Any) -> AdminSessionOut:
    return AdminSessionOut(
        id=session.id,
        device_name=session.device_name,
        ip_address=session.ip_address,
        is_active=session.is_active,
        last_active=session.last_active,
        created_at=session.created_at,
        revoked_at=session.revoked_at,
    )


class SessionsRevokedOut(V2Model):
    message: str
    revoked_count: int
