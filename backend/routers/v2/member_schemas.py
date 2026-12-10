"""Esquemas de v2 de membresias de empresa (`/companies/{id}/members` y `/rates`). Reexportados desde schemas.py."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from contracts import RatesConfig, validate_allowed_email_domain, validate_member_settings
from pydantic import EmailStr, Field, field_validator
from src.company.application.use_cases.common import MemberDetail

from routers.v2.base_schemas import V2Model


class UserBriefV2(V2Model):
    id: UUID
    email: str
    first_name: str | None = None
    last_name: str | None = None
    is_active: bool


class CompanyMemberV2(V2Model):
    user_id: UUID
    company_id: UUID
    role: str
    is_active: bool
    sort_order: int
    is_gross: bool
    rates_config: dict[str, Any]
    settings: dict[str, Any]
    joined_at: datetime | None = None
    user: UserBriefV2 | None = None


class MemberOut(CompanyMemberV2):
    """Membresia de los endpoints `/companies/{id}/members` y `/rates`: anade `updated_at` a la de `include=members`."""

    updated_at: datetime | None = None


class MemberDeleteOut(V2Model):
    deleted: bool
    deactivated: bool
    reason: str | None = None


class MemberAddIn(V2Model):
    email: EmailStr
    # Confirma el sobrecoste de Verde/Azul al superar los incluidos (issue #280)
    confirm_over_limit: bool = False

    @field_validator("email")
    @classmethod
    def _validate_email_domain(cls, value: EmailStr) -> str:
        return validate_allowed_email_domain(str(value))


class MemberStatusIn(V2Model):
    is_active: bool
    confirm_over_limit: bool = False


class MemberRoleIn(V2Model):
    # El rol `admin` de membresia esta reservado.
    role: Literal["worker", "manager"]
    confirm_over_limit: bool = False


class MemberRatesIn(V2Model):
    rates_config: RatesConfig
    # R-TAR-05: bruto/neto es del miembro. None (omitido) conserva el valor actual.
    is_gross: bool | None = None


class MemberSettingsIn(V2Model):
    settings: dict[str, Any]

    @field_validator("settings")
    @classmethod
    def _validate_settings(cls, value: dict[str, Any]) -> dict[str, Any]:
        # Lista blanca de claves de usuario y tamano maximo (M2).
        return validate_member_settings(value)


class MemberOrderIn(V2Model):
    user_ids: list[UUID] = Field(..., max_length=500)


# --- Conversion desde el dominio ---


def _member_v2(detail: MemberDetail) -> CompanyMemberV2:
    member, user = detail.member, detail.user
    return CompanyMemberV2(
        user_id=member.user_id,
        company_id=member.company_id,
        role=member.role.value,
        is_active=member.is_active,
        sort_order=member.sort_order,
        is_gross=bool(member.is_gross),
        rates_config=member.rates_config or {},
        settings=member.settings or {},
        joined_at=member.joined_at,
        user=UserBriefV2(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            is_active=user.is_active,
        )
        if user is not None
        else None,
    )


def member_out(detail: MemberDetail) -> MemberOut:
    return MemberOut(**_member_v2(detail).model_dump(), updated_at=detail.member.updated_at)
