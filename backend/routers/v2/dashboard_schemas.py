"""Esquemas de respuesta del dashboard del manager en v2 (#233). snake_case, mismos campos que los legados schemas.Dashboard*."""

from uuid import UUID

from routers.v2.base_schemas import V2Model


class DashboardPeriodMetricsOut(V2Model):
    total_hours: float = 0.0
    total_net: float = 0.0
    total_gross: float = 0.0
    unique_days: int = 0
    total_logs: int = 0
    active_members_count: int = 0


class DashboardTodayMemberOut(V2Model):
    user_id: UUID
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    role: str = "worker"
    hours: float = 0.0
    logs_count: int = 0


class DashboardTodayMetricsOut(V2Model):
    today_hours: float = 0.0
    today_logs_count: int = 0
    today_active_members_count: int = 0
    today_active_members: list[DashboardTodayMemberOut] = []


class DashboardTypeBreakdownOut(V2Model):
    type: str
    label: str
    unit: str = "hours"
    hours: float = 0.0
    net: float = 0.0
    gross: float = 0.0
    count: int = 0


class DashboardDailyBreakdownOut(V2Model):
    date: str
    day_of_week: int
    day_name: str
    hours: float = 0.0
    net: float = 0.0
    gross: float = 0.0
    count: int = 0


class DashboardWorkerSummaryOut(V2Model):
    user_id: UUID
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    role: str = "worker"
    sort_order: int = 1000
    is_active: bool = True
    total_hours: float = 0.0
    total_net: float = 0.0
    total_gross: float = 0.0
    unique_days: int = 0
    logs_count: int = 0
    types_breakdown: dict[str, float] = {}


class DashboardSummaryOut(V2Model):
    company_id: UUID
    company_name: str
    start_date: str
    end_date: str
    period_metrics: DashboardPeriodMetricsOut
    today_metrics: DashboardTodayMetricsOut
    type_breakdown: list[DashboardTypeBreakdownOut] = []
    daily_breakdown: list[DashboardDailyBreakdownOut] = []
    workers_summary: list[DashboardWorkerSummaryOut] = []
