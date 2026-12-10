"""
Value Object WorkDuration: Modela la duracion de una jornada o servicio.
"""

from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from contracts import MissingWorklogDatesError

from src.work_log.domain.value_objects.money import round_cents, safe_decimal


class WorkUnit(str, Enum):
    HOURS = "hours"
    DAYS = "days"
    FIXED = "fixed"


def compute_duration(unit: str, log_data: dict[str, Any]) -> Decimal:
    """Duracion exacta de un turno segun su unidad (fuente unica del calculo de importes, #230).

    hours: duration_hours; si es 0 o falta y hay start_time y end_time, diferencia en horas redondeada a centimos.
    days: dias naturales entre start_date y end_date, ambos incluidos (sin minimo).
    cualquier otra unidad: 1.
    """
    if unit == "hours":
        duration = safe_decimal(log_data.get("duration_hours") or 0)
        if not duration and log_data.get("start_time") and log_data.get("end_time"):
            st = log_data["start_time"]
            et = log_data["end_time"]
            start_minutes = Decimal(st.hour * 60 + st.minute) + Decimal(st.second) / Decimal(60)
            end_minutes = Decimal(et.hour * 60 + et.minute) + Decimal(et.second) / Decimal(60)
            diff = (end_minutes - start_minutes) / Decimal(60)
            if diff < Decimal("0"):
                diff += Decimal("24")
            duration = round_cents(diff)
        return duration

    if unit == "days":
        start_date = log_data.get("start_date")
        end_date = log_data.get("end_date")
        if not start_date or not end_date:
            raise MissingWorklogDatesError("Un turno con unidad 'days' requiere fecha de inicio y de fin")
        delta = end_date - start_date
        return Decimal(delta.days + 1)

    return Decimal("1")


@dataclass(frozen=True)
class WorkDuration:
    """Duracion de trabajo calculada segun unidad, horas o rango de fechas."""

    unit: WorkUnit
    value: float

    @classmethod
    def calculate(
        cls,
        unit: WorkUnit,
        duration_hours: Optional[float] = None,
        start_time: Optional[time] = None,
        end_time: Optional[time] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> "WorkDuration":
        log_data = {
            "duration_hours": duration_hours,
            "start_time": start_time,
            "end_time": end_time,
            "start_date": start_date,
            "end_date": end_date,
        }
        unit_value = unit.value if isinstance(unit, WorkUnit) else str(unit)
        return cls(unit=unit, value=float(compute_duration(unit_value, log_data)))
