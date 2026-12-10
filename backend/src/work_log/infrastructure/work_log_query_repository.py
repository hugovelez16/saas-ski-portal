"""
Implementacion de WorkLogQueryPort con SQLAlchemy (#232).

Lectura de turnos: listado, conteo, parte diario, agregados, facturacion y miembros para el parte.
Toda consulta recibe la empresa o el filtro explicito; los agregados se delegan en
work_log_aggregate_queries y la facturacion en billing_summary_query.
"""

from __future__ import annotations

from datetime import date

import models
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.domain.value_objects.work_log_read_models import (
    BillingSummaryRow,
    DailyReportMemberRow,
    SummaryRows,
)
from src.work_log.infrastructure import work_log_aggregate_queries as aggregates
from src.work_log.infrastructure.billing_summary_query import query_billing_summary
from src.work_log.infrastructure.work_log_mapper import SqlAlchemyWorkLogMapper
from src.work_log.infrastructure.work_log_query_filters import apply_work_log_filter

# Orden por defecto de miembro sin sort_order (igual que el legado)
_DEFAULT_SORT_ORDER = 1000


def _role_value(role) -> str:
    return role.value if hasattr(role, "value") else str(role)


class SqlAlchemyWorkLogQueryRepository(WorkLogQueryPort):
    def __init__(self, db: Session):
        self.db = db

    async def list(self, f: WorkLogFilter, skip: int, limit: int) -> list[WorkLog]:
        query = apply_work_log_filter(self.db, self.db.query(models.WorkLog), f)
        orm_logs = (
            query.order_by(models.WorkLog.start_date.desc(), models.WorkLog.start_time.desc(), models.WorkLog.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return [SqlAlchemyWorkLogMapper.to_domain(orm_log) for orm_log in orm_logs]

    async def count(self, f: WorkLogFilter) -> int:
        query = apply_work_log_filter(self.db, self.db.query(func.count(models.WorkLog.id)), f)
        return int(query.scalar() or 0)

    async def list_for_day(self, company_id: str, day: date) -> list[WorkLog]:
        f = WorkLogFilter(company_id=company_id, start_date=day, end_date=day)
        query = apply_work_log_filter(self.db, self.db.query(models.WorkLog), f)
        orm_logs = query.order_by(models.WorkLog.start_time.asc(), models.WorkLog.id.asc()).all()
        return [SqlAlchemyWorkLogMapper.to_domain(orm_log) for orm_log in orm_logs]

    async def summary_rows(self, f: WorkLogFilter) -> SummaryRows:
        return SummaryRows(
            totals=aggregates.query_totals(self.db, f),
            by_type=aggregates.query_by_type(self.db, f),
            by_day=aggregates.query_by_day(self.db, f),
            by_user=aggregates.query_by_user(self.db, f),
            net_items=aggregates.query_net_items(self.db, f),
            unit_items=aggregates.query_unit_items(self.db, f),
            definitions=await self.company_work_types(f.company_id) if f.company_id else {},
        )

    async def billing_summary(self, company_id: str, start_date: date, end_date: date) -> list[BillingSummaryRow]:
        rows = query_billing_summary(self.db, company_id, start_date, end_date)
        return [
            BillingSummaryRow(
                user_id=str(row.user_id),
                first_name=row.first_name,
                last_name=row.last_name,
                email=row.email,
                type=row.type,
                total_hours=float(row.total_hours or 0.0),
                total_net=float(row.total_net or 0.0),
                total_gross=float(row.total_gross or 0.0),
                unique_days=int(row.unique_days or 0),
                logs_count=int(row.logs_count or 0),
                is_active=bool(row.is_active),
                user_total_net=float(row.user_total_net or 0.0),
            )
            for row in rows
        ]

    async def daily_report_members(self, company_id: str) -> list[DailyReportMemberRow]:
        rows = (
            self.db.query(models.CompanyMember, models.User.first_name, models.User.last_name)
            .outerjoin(models.User, models.User.id == models.CompanyMember.user_id)
            .filter(models.CompanyMember.company_id == company_id)
            .order_by(models.CompanyMember.sort_order.asc(), models.CompanyMember.joined_at.asc())
            .all()
        )
        return [
            DailyReportMemberRow(
                user_id=str(member.user_id),
                first_name=first_name,
                last_name=last_name,
                role=_role_value(member.role),
                is_active=bool(member.is_active),
                sort_order=member.sort_order if member.sort_order is not None else _DEFAULT_SORT_ORDER,
            )
            for member, first_name, last_name in rows
        ]

    async def company_work_types(self, company_id: str) -> dict:
        definitions = (
            self.db.query(models.Company.worklog_definitions).filter(models.Company.id == company_id).scalar()
        )
        return definitions or {}
