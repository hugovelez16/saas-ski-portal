"""Esquemas de v2 de autenticacion (`/api/v2/auth/...`), en snake_case (ADR-0008)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import EmailStr

from routers.v2.base_schemas import V2Model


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
    company_id: UUID | None = None
    view_as: Literal["worker", "manager"] | None = None


def session_out(session: Any) -> SessionOut:
    return SessionOut(
        id=session.id,
        device_name=session.device_name,
        ip_address=session.ip_address,
        is_active=session.is_active,
        last_active=session.last_active,
        created_at=session.created_at,
    )
