"""Entidad de dominio: mes del plan de una empresa, activo o inactivo (issue #279).

`month` es siempre el dia 1 del mes; el caso de uso de escritura normaliza la fecha antes de guardarla.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass
class CompanyPlanMonth:
    company_id: Any
    month: date
    is_active: bool
    updated_at: datetime | None = None
