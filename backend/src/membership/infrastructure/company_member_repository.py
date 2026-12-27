"""
Implementacion de CompanyMemberRepositoryPort con SQLAlchemy.

Vive aparte de company_repository.py por el limite de lineas por fichero (ADR-0007). Transacciones: igual que
el repositorio de empresa, save y delete hacen commit (o rollback ante error).
"""

from typing import List, Optional, Set

import access_cache
import models
from redis_config import redis_manager
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from src.company.infrastructure.company_repository import DEPENDENT_DATA_MESSAGE
from src.membership.domain.entities.company_member import CompanyMember
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.membership.infrastructure.company_member_mapper import SqlAlchemyCompanyMemberMapper
from src.shared.domain.domain_exceptions import ConflictException
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _invalidate_member_caches(company_id, user_id) -> None:
    """Invalida las caches de acceso del usuario y de tarifas de la empresa al cambiar una membresia."""
    redis_manager.delete(f"company_rates:{company_id}")
    access_cache.invalidate_membership(user_id, company_id)


class SqlAlchemyCompanyMemberRepository(CompanyMemberRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def get_membership_sync(
        self,
        user_id: str,
        company_id: str,
        *,
        for_update: bool = False,
        only_active: bool = False,
    ) -> Optional[CompanyMember]:
        query = self.db.query(models.CompanyMember).filter(
            models.CompanyMember.user_id == user_id,
            models.CompanyMember.company_id == company_id,
        )
        if only_active:
            query = query.filter(models.CompanyMember.is_active.is_(True))
        if for_update:
            # Bloquea la fila y refresca el estado ya leido en la sesion.
            query = query.with_for_update().populate_existing()
        orm_m = query.first()
        return SqlAlchemyCompanyMemberMapper.to_domain(orm_m) if orm_m else None

    def get_active_membership_sync(self, user_id: str, company_id: str) -> Optional[CompanyMember]:
        return self.get_membership_sync(user_id, company_id, only_active=True)

    def list_companies_by_user_sync(self, user_id: str, is_active: Optional[bool] = None) -> List[CompanyMember]:
        query = self.db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user_id)
        if is_active is not None:
            query = query.filter(models.CompanyMember.is_active.is_(is_active))
        orm_list = query.all()
        return [SqlAlchemyCompanyMemberMapper.to_domain(m) for m in orm_list]

    def list_manager_company_ids_sync(self, user_id: str) -> Set[str]:
        rows = (
            self.db.query(models.CompanyMember.company_id)
            .join(models.Company, models.Company.id == models.CompanyMember.company_id)
            .filter(
                models.CompanyMember.user_id == user_id,
                models.CompanyMember.is_active.is_(True),
                models.Company.is_active.is_(True),
                models.CompanyMember.role.in_([models.CompanyRole.manager, models.CompanyRole.admin]),
            )
            .all()
        )
        return {str(company_id) for (company_id,) in rows}

    async def get_membership(
        self, user_id: str, company_id: str, *, for_update: bool = False
    ) -> Optional[CompanyMember]:
        return self.get_membership_sync(user_id, company_id, for_update=for_update)

    async def get_active_membership(self, user_id: str, company_id: str) -> Optional[CompanyMember]:
        return self.get_active_membership_sync(user_id, company_id)

    async def list_members_by_company(self, company_id: str, is_active: Optional[bool] = None) -> List[CompanyMember]:
        query = self.db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id)
        if is_active is not None:
            query = query.filter(models.CompanyMember.is_active.is_(is_active))
        orm_list = query.order_by(
            models.CompanyMember.sort_order.asc(),
            models.CompanyMember.joined_at.asc(),
            models.CompanyMember.user_id.asc(),
        ).all()
        return [SqlAlchemyCompanyMemberMapper.to_domain(m) for m in orm_list]

    async def list_companies_by_user(self, user_id: str, is_active: Optional[bool] = None) -> List[CompanyMember]:
        return self.list_companies_by_user_sync(user_id, is_active=is_active)

    async def list_manager_company_ids(self, user_id: str) -> Set[str]:
        return self.list_manager_company_ids_sync(user_id)

    async def save(self, member: CompanyMember, *, commit: bool = True) -> CompanyMember:
        existing = (
            self.db.query(models.CompanyMember)
            .filter(
                models.CompanyMember.user_id == member.user_id,
                models.CompanyMember.company_id == member.company_id,
            )
            .first()
        )
        if existing:
            existing.role = getattr(models.CompanyRole, member.role.value)
            existing.is_active = member.is_active
            existing.sort_order = member.sort_order
            existing.is_gross = bool(member.is_gross)
            # Copias: ver nota en CompanyRepository.save sobre la deteccion de cambios en JSONB.
            existing.rates_config = dict(member.rates_config)
            existing.settings = dict(member.settings)
            # Fuerza el UPDATE (y `updated_at`) aunque el valor no cambie.
            flag_modified(existing, "rates_config")
            flag_modified(existing, "settings")
            if commit:
                commit_or_rollback(self.db)
                self.db.refresh(existing)
                _invalidate_member_caches(member.company_id, member.user_id)
            else:
                self.db.flush()
            return SqlAlchemyCompanyMemberMapper.to_domain(existing)
        else:
            orm_m = SqlAlchemyCompanyMemberMapper.to_orm(member)
            self.db.add(orm_m)
            if commit:
                commit_or_rollback(self.db)
                self.db.refresh(orm_m)
                _invalidate_member_caches(member.company_id, member.user_id)
            else:
                self.db.flush()
            return SqlAlchemyCompanyMemberMapper.to_domain(orm_m)

    async def delete(self, user_id: str, company_id: str) -> None:
        try:
            self.db.query(models.CompanyMember).filter(
                models.CompanyMember.user_id == user_id,
                models.CompanyMember.company_id == company_id,
            ).delete(synchronize_session="fetch")
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictException(DEPENDENT_DATA_MESSAGE) from exc
        except SQLAlchemyError:
            self.db.rollback()
            raise
        _invalidate_member_caches(company_id, user_id)

    async def reorder(self, company_id: str, user_ids: List[str]) -> None:
        orm_members = (
            self.db.query(models.CompanyMember)
            .filter(models.CompanyMember.company_id == company_id, models.CompanyMember.user_id.in_(user_ids))
            .all()
        )
        positions = {str(user_id): index for index, user_id in enumerate(user_ids)}
        for orm_m in orm_members:
            orm_m.sort_order = positions[str(orm_m.user_id)]
        commit_or_rollback(self.db)
        # No invalida caches: el orden no cambia permisos y la cache de tarifas no depende de `sort_order`.

    async def release_locks(self) -> None:
        self.db.rollback()

    async def count_work_logs(self, user_id: str, company_id: str) -> int:
        return (
            self.db.query(models.WorkLog)
            .filter(
                models.WorkLog.user_id == user_id,
                models.WorkLog.company_id == company_id,
            )
            .count()
        )
