"""Esquemas de v2 del consumo mensual: panel de la empresa e informe de uso del PA, en snake_case (ADR-0008). Issue #281.

El panel no expone limites, modulos ni ajustes de plataforma: solo los campos del consumo y del plan.
"""

from datetime import date

from src.module.application.use_cases.get_usage_report import UsageReportRow
from src.module.domain.entities.company_usage_panel import CompanyUsagePanel, PlanKind

from routers.v2.base_schemas import V2Model


class UsagePanelOut(V2Model):
    month: date
    plan: str | None = None
    plan_kind: PlanKind
    monthly_fee: int | None = None
    included_monitors: int | None = None
    included_managers: int | None = None
    peak_monitors: int | None = None
    peak_managers: int | None = None
    extra_monitors: int | None = None
    extra_managers: int | None = None
    extra_cost: int | None = None
    estimated_total: int | None = None


class UsageReportRowOut(V2Model):
    company_id: str
    company_name: str
    plan: str | None = None
    plan_kind: PlanKind
    month_active: bool | None = None
    peak_monitors: int | None = None
    peak_managers: int | None = None


class UsageReportOut(V2Model):
    month: date
    rows: list[UsageReportRowOut]


def usage_panel_out(panel: CompanyUsagePanel) -> UsagePanelOut:
    return UsagePanelOut(
        month=panel.month,
        plan=panel.plan,
        plan_kind=panel.plan_kind,
        monthly_fee=panel.monthly_fee,
        included_monitors=panel.included_monitors,
        included_managers=panel.included_managers,
        peak_monitors=panel.peak_monitors,
        peak_managers=panel.peak_managers,
        extra_monitors=panel.extra_monitors,
        extra_managers=panel.extra_managers,
        extra_cost=panel.extra_cost,
        estimated_total=panel.estimated_total,
    )


def usage_report_out(month: date, rows: list[UsageReportRow]) -> UsageReportOut:
    return UsageReportOut(
        month=month,
        rows=[
            UsageReportRowOut(
                company_id=row.company_id,
                company_name=row.company_name,
                plan=row.plan,
                plan_kind=row.plan_kind,
                month_active=row.month_active,
                peak_monitors=row.peak_monitors,
                peak_managers=row.peak_managers,
            )
            for row in rows
        ],
    )
