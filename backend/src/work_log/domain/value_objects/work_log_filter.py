"""
Filtro comun de consulta de turnos (#232): parametros de rango, usuario, empresa y estado.

Rango con solape: un turno entra si `end_date >= start_date` y `start_date <= end_date`.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class WorkLogFilter:
    company_id: str | None = None
    user_id: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    only_active_companies: bool = False
