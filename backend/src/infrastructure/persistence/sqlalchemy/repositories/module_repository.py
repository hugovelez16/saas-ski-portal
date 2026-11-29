"""
Implementacion de ModuleRepositoryPort con SQLAlchemy (#229).

La guardia `company_has_live_module_sync` conserva la logica de la antigua guardia de crud (R-MOD-11, R-MOD-13).
Las escrituras confirman la transaccion o la revierten (patron de company_member_repository).
"""

import uuid
from datetime import datetime
from typing import Any, List, Optional

import models
from domain.entities.app_module import AppModule
from domain.entities.module_subscription import LIVE_SUBSCRIPTION_STATUSES
from domain.exceptions.domain_exceptions import EntityNotFoundException
from domain.ports.repositories.module_repository_port import ModuleRepositoryPort
from infrastructure.persistence.sqlalchemy.repositories.company_repository import _commit_or_rollback
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

MSG_MODULE_NOT_FOUND = "Módulo no encontrado."


def parse_uuid(value: Any) -> Optional[uuid.UUID]:
    """Convierte un id a UUID; None si es nulo o no es un UUID valido."""
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def live_subscription_clauses(now: datetime) -> list:
    """Filtro SQL de vigencia (R-MOD-11) construido con LIVE_SUBSCRIPTION_STATUSES del dominio."""
    return [
        models.ModuleSubscription.status.in_([models.SubscriptionStatus(s) for s in LIVE_SUBSCRIPTION_STATUSES]),
        or_(models.ModuleSubscription.expires_at.is_(None), models.ModuleSubscription.expires_at > now),
    ]


def to_domain_module(orm: models.AppModule) -> AppModule:
    return AppModule(
        id=orm.id,
        code_name=orm.code_name,
        name=orm.name,
        description=orm.description,
        is_active=orm.is_active,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class SqlAlchemyModuleRepository(ModuleRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def list_modules(self, include_inactive: bool = False) -> List[AppModule]:
        query = self.db.query(models.AppModule)
        if not include_inactive:
            query = query.filter(models.AppModule.is_active.is_(True))
        return [to_domain_module(m) for m in query.order_by(models.AppModule.name).all()]

    async def get_by_id(self, module_id: Any) -> Optional[AppModule]:
        mid = parse_uuid(module_id)
        if mid is None:
            return None
        orm_m = self.db.query(models.AppModule).filter(models.AppModule.id == mid).first()
        return to_domain_module(orm_m) if orm_m else None

    async def get_by_code(self, code_name: str) -> Optional[AppModule]:
        orm_m = self.db.query(models.AppModule).filter(models.AppModule.code_name == code_name).first()
        return to_domain_module(orm_m) if orm_m else None

    async def add(self, code_name: str, name: str, description: Optional[str], is_active: bool) -> AppModule:
        orm_m = models.AppModule(code_name=code_name, name=name, description=description, is_active=is_active)
        self.db.add(orm_m)
        _commit_or_rollback(self.db)
        self.db.refresh(orm_m)
        return to_domain_module(orm_m)

    async def save(self, module: AppModule) -> AppModule:
        orm_m = self.db.query(models.AppModule).filter(models.AppModule.id == parse_uuid(module.id)).first()
        if orm_m is None:
            raise EntityNotFoundException(MSG_MODULE_NOT_FOUND)
        orm_m.name = module.name
        orm_m.description = module.description
        orm_m.is_active = module.is_active
        _commit_or_rollback(self.db)
        self.db.refresh(orm_m)
        return to_domain_module(orm_m)

    async def list_live_modules_for_company(self, company_id: Any, now: datetime) -> List[AppModule]:
        cid = parse_uuid(company_id)
        if cid is None:
            return []
        live_module_ids = select(models.ModuleSubscription.module_id).where(
            models.ModuleSubscription.company_id == cid, *live_subscription_clauses(now)
        )
        rows = (
            self.db.query(models.AppModule)
            .filter(models.AppModule.is_active.is_(True), models.AppModule.id.in_(live_module_ids))
            .order_by(models.AppModule.name)
            .all()
        )
        return [to_domain_module(m) for m in rows]

    def company_has_live_module_sync(self, company_id: Any, code_name: str, now: datetime) -> bool:
        cid = parse_uuid(company_id)
        if cid is None:
            return False
        module = self.db.query(models.AppModule).filter(models.AppModule.code_name == code_name).first()
        if module is None or not module.is_active:
            return False
        company = self.db.query(models.Company).filter(models.Company.id == cid).first()
        if company is None or not company.is_active:
            return False
        live_sub = (
            self.db.query(models.ModuleSubscription.id)
            .filter(
                models.ModuleSubscription.company_id == cid,
                models.ModuleSubscription.module_id == module.id,
                *live_subscription_clauses(now),
            )
            .first()
        )
        return live_sub is not None
