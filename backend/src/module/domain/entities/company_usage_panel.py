"""Entidad de dominio: panel de consumo del mes de una empresa (issue #281, R-MOD-22, R-MOD-23, R-MOD-26).

`month` es siempre el dia 1 del mes. Los importes son None cuando no hay plan comercial o cuando falta algun pico
(un mes pasado sin fila de pico no tiene recuento facturable).
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

PlanKind = Literal["none", "commercial", "custom"]


@dataclass(frozen=True)
class CompanyUsagePanel:
    month: date
    plan: str | None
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
