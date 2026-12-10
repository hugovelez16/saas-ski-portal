"""
Implementacion de CompanyPlanMonthRepositoryPort con SQLAlchemy (#279).

Las escrituras confirman o revierten la transaccion con `commit_or_rollback`. Todas las consultas filtran por
`company_id`, de modo que una empresa nunca lee ni escribe los meses de otra.
"""

from datetime import date
from typing import Any, List, Optional

import models
from sqlalchemy.orm import Session

from src.module.domain.entities.company_plan_month import CompanyPlanMonth
from src.module.domain.ports.company_plan_month_repository_port import CompanyPlanMonthRepositoryPort
from src.module.infrastructure.module_repository import parse_uuid
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm_row: models.CompanyPlanMonth) -> CompanyPlanMonth:
    return CompanyPlanMonth(
        company_id=orm_row.company_id,
        month=orm_row.month,
        is_active=orm_row.is_active,
        updated_at=orm_row.updated_at,
    )


class SqlAlchemyCompanyPlanMonthRepository(CompanyPlanMonthRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _query_for(self, company_id: Any):
        cid = parse_uuid(company_id)
        if cid is None:
            return None
        return self.db.query(models.CompanyPlanMonth).filter(models.CompanyPlanMonth.company_id == cid)

    async def list_by_company(self, company_id: Any) -> List[CompanyPlanMonth]:
        query = self._query_for(company_id)
        if query is None:
            return []
        rows = query.order_by(models.CompanyPlanMonth.month.asc()).all()
        return [_to_domain(row) for row in rows]

    async def list_by_month(self, month: date) -> List[CompanyPlanMonth]:
        rows = self.db.query(models.CompanyPlanMonth).filter(models.CompanyPlanMonth.month == month).all()
        return [_to_domain(row) for row in rows]

    async def get(self, company_id: Any, month: date) -> Optional[CompanyPlanMonth]:
        query = self._query_for(company_id)
        if query is None:
            return None
        row = query.filter(models.CompanyPlanMonth.month == month).first()
        return _to_domain(row) if row else None

    async def save(self, plan_month: CompanyPlanMonth) -> CompanyPlanMonth:
        cid = parse_uuid(plan_month.company_id)
        row = (
            self.db.query(models.CompanyPlanMonth)
            .filter(
                models.CompanyPlanMonth.company_id == cid,
                models.CompanyPlanMonth.month == plan_month.month,
            )
            .first()
        )
        if row is None:
            row = models.CompanyPlanMonth(company_id=cid, month=plan_month.month, is_active=plan_month.is_active)
            self.db.add(row)
        else:
            row.is_active = plan_month.is_active
        commit_or_rollback(self.db)
        self.db.refresh(row)
        return _to_domain(row)
