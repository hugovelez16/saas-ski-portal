"""Entidad de dominio: pico mensual de monitores y responsables activos de una empresa (issue #280, R-MOD-23).

`month` es siempre el dia 1 del mes.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass
class CompanyMonthlyUsage:
    company_id: Any
    month: date
    peak_monitors: int
    peak_managers: int
    updated_at: datetime | None = None
