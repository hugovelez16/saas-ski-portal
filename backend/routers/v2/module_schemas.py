"""Esquemas de v2 de modulos y suscripciones (`/v2/modules...` y `/v2/admin/modules...`), en snake_case (ADR-0008).

`SubscriptionOut` es la vista de PA (empresa con `is_active`); `SubscriptionManagerOut` es la vista de manager
(R-MOD-10: la empresa solo lleva `id` y `name`).
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from src.module.domain.entities.app_module import AppModule
from src.module.domain.entities.module_subscription import SubscriptionView

from routers.v2.base_schemas import V2Model

SubscriptionStatus = Literal["active", "trial", "cancelled", "expired"]


class ModuleOut(V2Model):
    id: UUID
    code_name: str
    name: str
    description: str | None = None
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ModuleCreateIn(V2Model):
    code_name: str
    name: str
    description: str | None = None
    is_active: bool = True


class ModuleUpdateIn(V2Model):
    name: str | None = None
    description: str | None = None
    is_active: bool | None = None


class SubscriptionCreateIn(V2Model):
    module_id: UUID
    company_id: UUID
    status: SubscriptionStatus = "active"
    expires_at: datetime | None = None
    notes: str | None = None


class SubscriptionUpdateIn(V2Model):
    status: SubscriptionStatus | None = None
    expires_at: datetime | None = None
    notes: str | None = None


class SubscriptionCompanyBriefOut(V2Model):
    id: UUID
    name: str


class SubscriptionCompanyOut(SubscriptionCompanyBriefOut):
    is_active: bool


class SubscriptionOut(V2Model):
    id: UUID
    module_id: UUID
    company_id: UUID
    status: str
    expires_at: datetime | None = None
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    module: ModuleOut | None = None
    company: SubscriptionCompanyOut | None = None


class SubscriptionManagerOut(SubscriptionOut):
    company: SubscriptionCompanyBriefOut | None = None


def module_out(entity: AppModule) -> ModuleOut:
    """Convierte un modulo de dominio a `ModuleOut`."""
    return ModuleOut.model_validate(entity, from_attributes=True)


def _subscription_fields(view: SubscriptionView) -> dict:
    sub = view.subscription
    return {
        "id": sub.id,
        "module_id": sub.module_id,
        "company_id": sub.company_id,
        "status": sub.status,
        "expires_at": sub.expires_at,
        "notes": sub.notes,
        "created_at": sub.created_at,
        "updated_at": sub.updated_at,
        "module": module_out(view.module) if view.module is not None else None,
    }


def subscription_out(view: SubscriptionView) -> SubscriptionOut:
    """Vista completa de suscripcion (PA): modulo y empresa embebidos con `is_active`."""
    company = None
    if view.company is not None:
        company = SubscriptionCompanyOut(id=view.company.id, name=view.company.name, is_active=view.company.is_active)
    return SubscriptionOut(**_subscription_fields(view), company=company)


def subscription_manager_out(view: SubscriptionView) -> SubscriptionManagerOut:
    """Vista reducida de suscripcion (manager): la empresa solo lleva `id` y `name`."""
    company = None
    if view.company is not None:
        company = SubscriptionCompanyBriefOut(id=view.company.id, name=view.company.name)
    return SubscriptionManagerOut(**_subscription_fields(view), company=company)
