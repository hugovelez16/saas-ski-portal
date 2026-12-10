"""Esquemas de lectura de turnos de la API v2 (#232): resumen, informe, facturacion y parte diario.

Mismos campos y tipos que los esquemas legacy de backend/schemas.py, en snake_case.
Las dos vistas del parte diario no comparten clase de turno: la del worker no declara ningun
campo de importe (P-14), ni en el modelo ni en su JSON schema.
"""

from datetime import date as dt_date
from datetime import time
from typing import Any
from uuid import UUID

from pydantic import EmailStr

from routers.v2.base_schemas import V2Model
from routers.v2.work_log_schemas import WorkLogOut


class WorkLogTotalsOut(V2Model):
    """Totales del resumen. total_hours solo suma turnos de unidad hours; total_days, los de unidad days (#339)."""

    logs_count: int
    total_hours: float
    total_days: float = 0
    fixed_count: int = 0
    total_net: float
    total_gross: float
    unique_days: int
    active_users: int


class WorkLogTypeTotalsOut(V2Model):
    type: str
    logs_count: int
    hours: float
    net: float
    gross: float
    unit: str = "hours"


class WorkLogDayTotalsOut(V2Model):
    date: dt_date
    logs_count: int
    hours: float
    net: float
    gross: float


class WorkLogUserTotalsOut(V2Model):
    user_id: UUID
    first_name: str | None
    last_name: str | None
    email: str | None
    logs_count: int
    hours: float
    net: float
    gross: float
    unique_days: int


class WorkLogSummaryOut(V2Model):
    start_date: dt_date
    end_date: dt_date
    totals: WorkLogTotalsOut
    by_type: list[WorkLogTypeTotalsOut]
    by_day: list[WorkLogDayTotalsOut]
    by_user: list[WorkLogUserTotalsOut]


class WorkLogReportOut(V2Model):
    """Turnos y resumen para el modulo de informes (R-MOD-15)."""

    items: list[WorkLogOut]
    total: int
    summary: WorkLogSummaryOut


class BillingSummaryItemOut(V2Model):
    user_id: UUID
    first_name: str | None = None
    last_name: str | None = None
    email: EmailStr
    type: str | None = None
    total_hours: float
    total_net: float
    total_gross: float
    unique_days: int
    logs_count: int
    is_active: bool = True
    user_total_net: float | None = None


class DailyReportMemberOut(V2Model):
    user_id: UUID
    first_name: str | None = None
    last_name: str | None = None
    role: str
    is_active: bool
    sort_order: int


class DailyReportLogWorkerOut(V2Model):
    """Turno del parte diario sin importes: es el que recibe el worker [P-14]."""

    id: UUID
    user_id: UUID
    company_id: UUID | None = None
    type: str
    start_date: dt_date
    end_date: dt_date
    start_time: time | None = None
    end_time: time | None = None
    duration: float | None = None
    description: str | None = None


class DailyReportLogFullOut(DailyReportLogWorkerOut):
    net_amount: float | None = None
    gross_amount: float | None = None


class DailyReportWorkerOut(V2Model):
    company_id: UUID
    date: dt_date
    members: list[DailyReportMemberOut]
    work_types: dict[str, dict[str, Any]]
    logs: list[DailyReportLogWorkerOut]


class DailyReportFullOut(V2Model):
    company_id: UUID
    date: dt_date
    members: list[DailyReportMemberOut]
    work_types: dict[str, dict[str, Any]]
    logs: list[DailyReportLogFullOut]
