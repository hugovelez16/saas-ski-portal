"""
Implementacion de CompanyRepositoryPort con SQLAlchemy.
El repositorio de membresias (CompanyMemberRepositoryPort) vive en company_member_repository.py
y el de usuarios en user_repository.py.

Transacciones: save y delete hacen commit (o rollback ante error). Por eso el caso de uso debe llamar
a audit.record ANTES de save/delete: la entrada de auditoria se confirma en la misma transaccion
que la operacion auditada.
"""

from typing import Dict, List, Optional

import access_cache
import models
from domain.entities.company import Company
from domain.exceptions.domain_exceptions import ConflictException
from domain.ports.repositories.company_repository_port import CompanyRepositoryPort
from infrastructure.persistence.sqlalchemy.mappers.company_mapper import (
    SqlAlchemyCompanyMapper,
    merge_stored_settings,
)
from redis_config import redis_manager
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

DEPENDENT_DATA_MESSAGE = "No se puede eliminar: existen datos dependientes"


def _commit_or_rollback(db: Session) -> None:
    """Confirma la transaccion; ante error de SQLAlchemy la revierte para no dejar la sesion rota."""
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise


class SqlAlchemyCompanyRepository(CompanyRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def get_by_id(self, company_id: str) -> Optional[Company]:
        orm_c = self.db.query(models.Company).filter(models.Company.id == company_id).first()
        return SqlAlchemyCompanyMapper.to_domain(orm_c) if orm_c else None

    async def get_by_name(self, name: str) -> Optional[Company]:
        orm_c = self.db.query(models.Company).filter(models.Company.name == name).first()
        return SqlAlchemyCompanyMapper.to_domain(orm_c) if orm_c else None

    async def list_companies(self, *, skip: int = 0, limit: int = 100) -> List[Company]:
        orm_list = (
            self.db.query(models.Company)
            .order_by(models.Company.name.asc(), models.Company.id.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return [SqlAlchemyCompanyMapper.to_domain(c) for c in orm_list]

    async def count_companies(self) -> int:
        return self.db.query(models.Company).count()

    async def save(self, company: Company, *, commit: bool = True) -> Company:
        existing = self.db.query(models.Company).filter(models.Company.id == company.id).first()
        if existing:
            existing.name = company.name
            # Copia: el dominio puede reutilizar el mismo dict, y SQLAlchemy no detectaria el cambio en JSONB.
            existing.tax_config = dict(company.tax_config)
            existing.worklog_definitions = dict(company.worklog_definitions)
            existing.settings = merge_stored_settings(company.settings, company.platform_settings)
            existing.is_active = company.is_active
            existing.is_managed = company.is_managed
            if commit:
                _commit_or_rollback(self.db)
                self.db.refresh(existing)
                # Suspension, gestion o nombre cambian los hechos de acceso cacheados.
                access_cache.invalidate_company(existing.id)
            else:
                self.db.flush()
            return SqlAlchemyCompanyMapper.to_domain(existing)
        else:
            orm_c = SqlAlchemyCompanyMapper.to_orm(company)
            self.db.add(orm_c)
            if commit:
                _commit_or_rollback(self.db)
                self.db.refresh(orm_c)
            else:
                self.db.flush()
            return SqlAlchemyCompanyMapper.to_domain(orm_c)

    async def delete(self, company_id: str) -> None:
        # Borrado masivo: sin cascada ORM (que anularia work_logs.company_id en silencio).
        # Si quedan dependencias la BD rechaza el borrado; el llamador debe consultar count_dependencies antes.
        try:
            self.db.query(models.Company).filter(models.Company.id == company_id).delete(
                synchronize_session="fetch"
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictException(DEPENDENT_DATA_MESSAGE) from exc
        except SQLAlchemyError:
            self.db.rollback()
            raise
        access_cache.invalidate_company(company_id)

    async def count_dependencies(self, company_id: str) -> Dict[str, int]:
        members = self.db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).count()
        work_logs = self.db.query(models.WorkLog).filter(models.WorkLog.company_id == company_id).count()
        subscriptions = (
            self.db.query(models.ModuleSubscription).filter(models.ModuleSubscription.company_id == company_id).count()
        )
        return {"members": members, "work_logs": work_logs, "subscriptions": subscriptions}

    async def count_work_logs_by_types(self, company_id: str, shift_types: List[str]) -> Dict[str, int]:
        counts = {shift_type: 0 for shift_type in shift_types}
        if not shift_types:
            return counts
        rows = (
            self.db.query(models.WorkLog.type, func.count(models.WorkLog.id))
            .filter(models.WorkLog.company_id == company_id, models.WorkLog.type.in_(shift_types))
            .group_by(models.WorkLog.type)
            .all()
        )
        for shift_type, count in rows:
            counts[shift_type] = int(count)
        return counts

    async def count_member_rates_by_types(self, company_id: str, shift_types: List[str]) -> Dict[str, int]:
        counts = {shift_type: 0 for shift_type in shift_types}
        if not shift_types:
            return counts
        members = self.db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).all()
        for member in members:
            rates = member.rates_config or {}
            if not isinstance(rates, dict):
                continue
            for shift_type in shift_types:
                if shift_type in rates:
                    counts[shift_type] += 1
        return counts

    async def remove_shift_types_from_rates(self, company_id: str, shift_types: List[str]) -> None:
        if not shift_types:
            return
        targets = set(shift_types)
        members = self.db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).all()
        changed = False
        for member in members:
            rates = member.rates_config
            if not isinstance(rates, dict):
                continue
            if any(shift_type in rates for shift_type in targets):
                member.rates_config = {k: v for k, v in rates.items() if k not in targets}
                flag_modified(member, "rates_config")
                changed = True
        if changed:
            _commit_or_rollback(self.db)
            redis_manager.delete(f"company_rates:{company_id}")
