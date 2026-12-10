"""
Modelos de lectura de turnos (#232): filas agregadas que devuelven los puertos de consulta.

Las tuplas siguen el orden de las columnas de las consultas SQL de lectura de turnos.
"""

from dataclasses import dataclass, field
from datetime import date

from src.work_log.domain.entities.work_log import WorkLog


@dataclass(frozen=True)
class SummaryRows:
    """Filas crudas de los agregados de turnos. Las cifras de importe por grupo se recalculan en el builder.

    totals: (count, hours, net_sql, gross, unique_days, active_users)
    by_type: [(type, count, hours, net_sql, gross)]
    by_day: [(start_date, count, hours, net_sql, gross)]
    by_user: [(user_id, first_name, last_name, email, count, hours, net_sql, gross, unique_days)]
    net_items: [(user_id, type, start_date, gross_amount, net_amount, calculation_snapshot)]
    unit_items: [(type, start_date, end_date, duration)] de cada turno; alimenta los totales por unidad (#339)
    definitions: worklog_definitions de la empresa ({} si no hay empresa); la unidad de cada tipo sale de aqui (#339)
    """

    totals: tuple
    by_type: list[tuple] = field(default_factory=list)
    by_day: list[tuple] = field(default_factory=list)
    by_user: list[tuple] = field(default_factory=list)
    net_items: list[tuple] = field(default_factory=list)
    unit_items: list[tuple] = field(default_factory=list)
    definitions: dict = field(default_factory=dict)


@dataclass(frozen=True)
class BillingSummaryRow:
    """Fila de facturacion por usuario y tipo (funcion get_billing_summary de PostgreSQL)."""

    user_id: str
    first_name: str | None
    last_name: str | None
    email: str | None
    type: str
    total_hours: float
    total_net: float
    total_gross: float
    unique_days: int
    logs_count: int
    is_active: bool
    user_total_net: float


@dataclass(frozen=True)
class DailyReportMemberRow:
    """Miembro de la empresa para el parte diario. sort_order vale 1000 si la columna es nula."""

    user_id: str
    first_name: str | None
    last_name: str | None
    role: str
    is_active: bool
    sort_order: int


@dataclass(frozen=True)
class DailyReport:
    """Parte diario de la empresa: turnos que cubren el dia, miembros y tipos de turno de la empresa."""

    company_id: str
    date: date
    members: list[DailyReportMemberRow]
    work_types: dict
    logs: list[WorkLog]
