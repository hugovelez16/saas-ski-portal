"""
Implementacion de CompanyMonthlyUsageRepositoryPort con SQLAlchemy (#280, R-MOD-23).

`raise_peak` es un upsert atomico que sube cada pico a max(guardado, nuevo) y nunca lo baja. Hace `flush` y no
`commit`: la escritura del pico se confirma junto con el miembro en la misma transaccion (R-AUD-01). Todas las
consultas filtran por `company_id`, de modo que una empresa nunca lee ni escribe el pico de otra.
"""

from datetime import UTC, datetime
from typing import Any, Optional

import models
from sqlalchemy import case
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from src.module.domain.entities.company_monthly_usage import CompanyMonthlyUsage
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.module.infrastructure.module_repository import parse_uuid


def _to_domain(orm_row: models.CompanyMonthlyUsage) -> CompanyMonthlyUsage:
    return CompanyMonthlyUsage(
        company_id=orm_row.company_id,
        month=orm_row.month,
        peak_monitors=orm_row.peak_monitors,
        peak_managers=orm_row.peak_managers,
        updated_at=orm_row.updated_at,
    )


class SqlAlchemyCompanyMonthlyUsageRepository(CompanyMonthlyUsageRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _query_for(self, company_id: Any):
        cid = parse_uuid(company_id)
        if cid is None:
            return None
        return self.db.query(models.CompanyMonthlyUsage).filter(models.CompanyMonthlyUsage.company_id == cid)

    async def get(self, company_id: Any, month: Any) -> Optional[CompanyMonthlyUsage]:
        query = self._query_for(company_id)
        if query is None:
            return None
        row = query.filter(models.CompanyMonthlyUsage.month == month).first()
        return _to_domain(row) if row else None

    async def list_by_month(self, month: Any) -> list[CompanyMonthlyUsage]:
        rows = self.db.query(models.CompanyMonthlyUsage).filter(models.CompanyMonthlyUsage.month == month).all()
        return [_to_domain(row) for row in rows]

    async def raise_peak(self, company_id: Any, month: Any, *, monitors: int, managers: int) -> None:
        cid = parse_uuid(company_id)
        if cid is None:
            return
        table = models.CompanyMonthlyUsage.__table__
        now = datetime.now(UTC)
        dialect = self.db.get_bind().dialect.name
        insert_fn = postgresql.insert if dialect == "postgresql" else sqlite.insert
        stmt = insert_fn(table).values(
            company_id=cid,
            month=month,
            peak_monitors=monitors,
            peak_managers=managers,
            updated_at=now,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.company_id, table.c.month],
            set_={
                "peak_monitors": case(
                    (stmt.excluded.peak_monitors > table.c.peak_monitors, stmt.excluded.peak_monitors),
                    else_=table.c.peak_monitors,
                ),
                "peak_managers": case(
                    (stmt.excluded.peak_managers > table.c.peak_managers, stmt.excluded.peak_managers),
                    else_=table.c.peak_managers,
                ),
                "updated_at": now,
            },
        )
        self.db.execute(stmt)
        self.db.flush()
