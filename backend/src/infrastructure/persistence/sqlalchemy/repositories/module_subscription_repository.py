"""
Implementacion de ModuleSubscriptionRepositoryPort con SQLAlchemy (#229).

Las escrituras confirman o revierten la transaccion. Una violacion del indice unico
`uq_module_subscriptions_active_company` se traduce a ConflictException (R-MOD-12).
"""

from datetime import datetime
from typing import Any, List, Optional

import models
from domain.entities.module_subscription import ModuleSubscription, SubscriptionCompany, SubscriptionView
from domain.exceptions.domain_exceptions import ConflictException, EntityNotFoundException
from domain.ports.repositories.module_repository_port import ModuleSubscriptionRepositoryPort
from infrastructure.persistence.sqlalchemy.repositories.company_repository import _commit_or_rollback
from infrastructure.persistence.sqlalchemy.repositories.module_repository import (
    live_subscription_clauses,
    parse_uuid,
    to_domain_module,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

MSG_DUPLICATE = "La empresa ya tiene este modulo activo"
MSG_SUBSCRIPTION_NOT_FOUND = "Suscripción no encontrada."


def _to_domain_subscription(orm_s: models.ModuleSubscription) -> ModuleSubscription:
    status = orm_s.status
    return ModuleSubscription(
        id=orm_s.id,
        module_id=orm_s.module_id,
        company_id=orm_s.company_id,
        status=getattr(status, "value", status),
        expires_at=orm_s.expires_at,
        notes=orm_s.notes,
        created_at=orm_s.created_at,
        updated_at=orm_s.updated_at,
    )


def _to_view(orm_s: models.ModuleSubscription) -> SubscriptionView:
    company = None
    if orm_s.company is not None:
        company = SubscriptionCompany(id=orm_s.company.id, name=orm_s.company.name, is_active=orm_s.company.is_active)
    module = to_domain_module(orm_s.module) if orm_s.module is not None else None
    return SubscriptionView(subscription=_to_domain_subscription(orm_s), module=module, company=company)


class SqlAlchemyModuleSubscriptionRepository(ModuleSubscriptionRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _views_query(self):
        return self.db.query(models.ModuleSubscription).options(
            joinedload(models.ModuleSubscription.module),
            joinedload(models.ModuleSubscription.company),
        )

    def _commit(self, orm_s: models.ModuleSubscription) -> None:
        try:
            _commit_or_rollback(self.db)
        except IntegrityError as exc:
            # Solo el indice unico de suscripcion vigente es un duplicado (R-MOD-12); el resto se propaga.
            detail = str(getattr(exc, "orig", exc)).lower()
            if "uq_module_subscriptions_active_company" in detail or "unique constraint failed: module_subscriptions" in detail:
                raise ConflictException(MSG_DUPLICATE) from exc
            raise
        self.db.refresh(orm_s)

    async def get_by_id(self, sub_id: Any) -> Optional[ModuleSubscription]:
        sid = parse_uuid(sub_id)
        if sid is None:
            return None
        orm_s = self.db.query(models.ModuleSubscription).filter(models.ModuleSubscription.id == sid).first()
        return _to_domain_subscription(orm_s) if orm_s else None

    async def list_views(self, company_id: Any = None, module_id: Any = None) -> List[SubscriptionView]:
        query = self._views_query()
        if company_id is not None:
            cid = parse_uuid(company_id)
            if cid is None:
                return []
            query = query.filter(models.ModuleSubscription.company_id == cid)
        if module_id is not None:
            mid = parse_uuid(module_id)
            if mid is None:
                return []
            query = query.filter(models.ModuleSubscription.module_id == mid)
        rows = query.order_by(models.ModuleSubscription.created_at.desc()).all()
        return [_to_view(r) for r in rows]

    async def exists_live(self, module_id: Any, company_id: Any, now: datetime, exclude_id: Any = None) -> bool:
        mid, cid = parse_uuid(module_id), parse_uuid(company_id)
        if mid is None or cid is None:
            return False
        query = self.db.query(models.ModuleSubscription.id).filter(
            models.ModuleSubscription.module_id == mid,
            models.ModuleSubscription.company_id == cid,
            *live_subscription_clauses(now),
        )
        eid = parse_uuid(exclude_id)
        if eid is not None:
            query = query.filter(models.ModuleSubscription.id != eid)
        return query.first() is not None

    async def add(
        self,
        module_id: Any,
        company_id: Any,
        status: str,
        expires_at: Optional[datetime],
        notes: Optional[str],
    ) -> ModuleSubscription:
        orm_s = models.ModuleSubscription(
            module_id=parse_uuid(module_id),
            company_id=parse_uuid(company_id),
            status=models.SubscriptionStatus(status),
            expires_at=expires_at,
            notes=notes,
        )
        self.db.add(orm_s)
        self._commit(orm_s)
        return _to_domain_subscription(orm_s)

    async def save(self, subscription: ModuleSubscription) -> ModuleSubscription:
        orm_s = (
            self.db.query(models.ModuleSubscription)
            .filter(models.ModuleSubscription.id == parse_uuid(subscription.id))
            .first()
        )
        if orm_s is None:
            raise EntityNotFoundException(MSG_SUBSCRIPTION_NOT_FOUND)
        orm_s.status = models.SubscriptionStatus(subscription.status)
        orm_s.expires_at = subscription.expires_at
        orm_s.notes = subscription.notes
        self._commit(orm_s)
        return _to_domain_subscription(orm_s)

    async def get_view(self, sub_id: Any) -> Optional[SubscriptionView]:
        sid = parse_uuid(sub_id)
        if sid is None:
            return None
        orm_s = self._views_query().filter(models.ModuleSubscription.id == sid).first()
        return _to_view(orm_s) if orm_s else None
