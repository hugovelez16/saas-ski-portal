"""Esquemas de v2 de usuarios (`/me`, `/users/{id}` y `/admin/users...`), en snake_case (ADR-0008)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from contracts import validate_allowed_email_domain
from pydantic import EmailStr, field_validator
from src.shared.domain.control_chars import has_control_chars

from routers.v2.base_schemas import V2Model


def _reject_control_chars_in_name(value: str | None) -> str | None:
    """Rechaza nombre o apellido con caracteres de control (#585). None se admite."""
    if value is not None and has_control_chars(value):
        raise ValueError("El campo no admite caracteres de control")
    return value


class UserOut(V2Model):
    id: UUID
    email: str
    first_name: str | None = None
    last_name: str | None = None
    role: str
    is_active: bool
    is_manager: bool = False
    is_active_worker: bool = False
    must_change_password: bool = False
    has_password: bool = True
    is_2fa_enabled: bool = False
    is_impersonated: bool = False
    is_platform_admin: bool = False
    active_company_id: UUID | None = None
    active_role: str | None = None
    view_as: str | None = None
    is_read_only_view: bool = False
    created_at: datetime | None = None


class UserCreateIn(V2Model):
    email: EmailStr
    first_name: str | None = None
    last_name: str | None = None
    company_id: UUID | None = None
    send_email: bool = True
    confirm_over_limit: bool = False

    @field_validator("email")
    @classmethod
    def _validate_email_domain(cls, value: EmailStr) -> str:
        return validate_allowed_email_domain(str(value))

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_names(cls, value: str | None) -> str | None:
        return _reject_control_chars_in_name(value)


class UserUpdateIn(V2Model):
    first_name: str | None = None
    last_name: str | None = None
    email: EmailStr | None = None
    # R-ACC-65: ningun endpoint concede el rol admin; solo se admite degradar a user.
    role: Literal["user"] | None = None
    is_active: bool | None = None

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_names(cls, value: str | None) -> str | None:
        return _reject_control_chars_in_name(value)

    @field_validator("email")
    @classmethod
    def _validate_email_domain(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return validate_allowed_email_domain(str(value))


class MyProfileUpdateIn(V2Model):
    first_name: str | None = None
    last_name: str | None = None

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_names(cls, value: str | None) -> str | None:
        return _reject_control_chars_in_name(value)


class PasswordChangeIn(V2Model):
    current_password: str = ""
    new_password: str


def user_out(user: Any, **extra: Any) -> UserOut:
    """Convierte una entidad de dominio `User` (o un modelo con los mismos campos) a `UserOut`."""
    role = getattr(user.role, "value", user.role)
    return UserOut(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=str(role),
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        has_password=bool(getattr(user, "has_password", True)),
        is_2fa_enabled=bool(user.is_2fa_enabled),
        created_at=user.created_at,
        **extra,
    )
