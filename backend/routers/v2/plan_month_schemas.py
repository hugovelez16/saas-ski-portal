"""Esquemas de v2 de meses del plan de empresa (`/v2/admin/companies/{company_id}/plan-months...`), en snake_case
(ADR-0008). Issue #279.
"""

from datetime import date, datetime

from src.module.domain.entities.company_plan_month import CompanyPlanMonth

from routers.v2.base_schemas import V2Model


class PlanMonthIn(V2Model):
    is_active: bool


class PlanMonthOut(V2Model):
    month: date
    is_active: bool
    updated_at: datetime | None = None


def plan_month_out(row: CompanyPlanMonth) -> PlanMonthOut:
    return PlanMonthOut(month=row.month, is_active=row.is_active, updated_at=row.updated_at)
