"""
Entidad de Dominio WorkLog: Representa el registro de una jornada, turno o clase.

Espejo de las columnas de `models.WorkLog`. Importes y duracion llegan tal cual del almacen (Decimal o float).
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

COLUMN_NAMES = (
    "id",
    "user_id",
    "company_id",
    "type",
    "start_date",
    "end_date",
    "start_time",
    "end_time",
    "duration",
    "description",
    "extra_data",
    "net_amount",
    "gross_amount",
    "calculation_snapshot",
    "created_at",
    "updated_at",
)


@dataclass
class WorkLog:
    user_id: str
    type: str
    start_date: date
    end_date: date
    id: str | None = None
    company_id: str | None = None
    start_time: time | None = None
    end_time: time | None = None
    duration: Decimal | float | None = None
    description: str | None = None
    extra_data: dict[str, Any] = field(default_factory=dict)
    net_amount: Decimal | float | None = None
    gross_amount: Decimal | float | None = None
    calculation_snapshot: dict[str, Any] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def group_id(self) -> str | None:
        return (self.extra_data or {}).get("group_id")

    def column_values(self) -> dict[str, Any]:
        """Valores de las columnas por nombre (fuente del calculo de una edicion)."""
        return {name: getattr(self, name) for name in COLUMN_NAMES}
