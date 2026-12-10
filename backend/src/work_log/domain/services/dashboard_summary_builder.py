"""
Compone el resumen del dashboard del manager (#233) a partir de los bloques de periodo, hoy y trabajadores.

Devuelve un dict JSON-able en snake_case: mismas claves y valores que el antiguo get_dashboard_summary de v1, retirado.
"""

from datetime import date

from src.work_log.domain.services import dashboard_period_block as period
from src.work_log.domain.services.dashboard_today_block import today_metrics
from src.work_log.domain.services.dashboard_workers_block import workers_summary
from src.work_log.domain.value_objects.dashboard_read_models import (
    DashboardCompanyRow,
    DashboardLogRow,
    DashboardMemberRow,
)


def build_dashboard_summary(
    company: DashboardCompanyRow,
    members: list[DashboardMemberRow],
    period_logs: list[DashboardLogRow],
    today_logs: list[DashboardLogRow],
    start_date: date | None,
    end_date: date | None,
) -> dict:
    return {
        "company_id": company.id,
        "company_name": company.name,
        "start_date": start_date.isoformat() if start_date else "",
        "end_date": end_date.isoformat() if end_date else "",
        "period_metrics": period.period_metrics(period_logs),
        "today_metrics": today_metrics(members, today_logs),
        "type_breakdown": period.type_breakdown(period_logs, company.worklog_definitions),
        "daily_breakdown": period.daily_breakdown(period_logs),
        "workers_summary": workers_summary(members, period_logs),
    }
