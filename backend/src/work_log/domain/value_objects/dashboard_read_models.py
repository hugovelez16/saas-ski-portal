"""Filas de lectura del dashboard del manager (#233). Dataclasses inmutables, sin ORM.

Los ids llegan ya como str. Los importes son los valores guardados (Decimal o float); el dominio los normaliza.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class DashboardCompanyRow:
    id: str
    name: str
    worklog_definitions: dict


@dataclass(frozen=True)
class DashboardMemberRow:
    user_id: str
    first_name: str | None
    last_name: str | None
    email: str | None
    role: str
    is_active: bool
    sort_order: int


@dataclass(frozen=True)
class DashboardLogRow:
    user_id: str
    type: str
    start_date: date
    duration: Decimal | float | None
    gross_amount: Decimal | float | None
    net_amount: Decimal | float | None
    calculation_snapshot: dict | None
    first_name: str | None
    last_name: str | None
    email: str | None
