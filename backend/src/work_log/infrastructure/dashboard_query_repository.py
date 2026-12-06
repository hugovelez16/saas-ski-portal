"""
Implementacion de DashboardQueryPort con SQLAlchemy (#233).

Cada consulta filtra por company_id. El usuario se une por outer join: si falta, los nombres y el email son None
(igual que el joinedload del legado).
"""

from __future__ import annotations

import uuid
from datetime import date

import models
from sqlalchemy.orm import Session

from src.work_log.domain.ports.dashboard_query_port import DashboardQueryPort
from src.work_log.domain.value_objects.dashboard_read_models import (
    DashboardCompanyRow,
    DashboardLogRow,
    DashboardMemberRow,
)

# Orden por defecto de miembro sin sort_order (igual que el legado)
_DEFAULT_SORT_ORDER = 1000


def _uuid(value) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _role_value(role) -> str:
    return role.value if hasattr(role, "value") else str(role)


def _log_row(log: models.WorkLog, first_name, last_name, email) -> DashboardLogRow:
    return DashboardLogRow(
        user_id=str(log.user_id),
        type=log.type,
        start_date=log.start_date,
        duration=log.duration,
        gross_amount=log.gross_amount,
        net_amount=log.net_amount,
        calculation_snapshot=log.calculation_snapshot,
        first_name=first_name,
        last_name=last_name,
        email=email,
    )


class SqlAlchemyDashboardQueryRepository(DashboardQueryPort):
    def __init__(self, db: Session):
        self.db = db

    async def company(self, company_id: str) -> DashboardCompanyRow | None:
        company = self.db.query(models.Company).filter(models.Company.id == _uuid(company_id)).first()
        if company is None:
            return None
        return DashboardCompanyRow(
            id=str(company.id),
            name=company.name,
            worklog_definitions=company.worklog_definitions or {},
        )

    async def members(self, company_id: str) -> list[DashboardMemberRow]:
        rows = (
            self.db.query(models.CompanyMember, models.User.first_name, models.User.last_name, models.User.email)
            .outerjoin(models.User, models.User.id == models.CompanyMember.user_id)
            .filter(models.CompanyMember.company_id == _uuid(company_id))
            .order_by(models.CompanyMember.sort_order.asc(), models.CompanyMember.joined_at.asc())
            .all()
        )
        return [
            DashboardMemberRow(
                user_id=str(member.user_id),
                first_name=first_name,
                last_name=last_name,
                email=email,
                role=_role_value(member.role),
                is_active=bool(member.is_active),
                sort_order=member.sort_order if member.sort_order is not None else _DEFAULT_SORT_ORDER,
            )
            for member, first_name, last_name, email in rows
        ]

    async def period_logs(
        self, company_id: str, start_date: date | None, end_date: date | None
    ) -> list[DashboardLogRow]:
        query = self._logs_query(company_id)
        if start_date is not None:
            query = query.filter(models.WorkLog.end_date >= start_date)
        if end_date is not None:
            query = query.filter(models.WorkLog.start_date <= end_date)
        return [_log_row(*row) for row in query.all()]

    async def today_logs(self, company_id: str, today: date) -> list[DashboardLogRow]:
        query = self._logs_query(company_id).filter(
            models.WorkLog.start_date <= today,
            models.WorkLog.end_date >= today,
        )
        return [_log_row(*row) for row in query.all()]

    def _logs_query(self, company_id: str):
        return (
            self.db.query(
                models.WorkLog,
                models.User.first_name,
                models.User.last_name,
                models.User.email,
            )
            .outerjoin(models.User, models.User.id == models.WorkLog.user_id)
            .filter(models.WorkLog.company_id == _uuid(company_id))
        )
