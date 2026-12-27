"""Esquemas de la API v2 de turnos (snake_case, sin alias). Mismas reglas de entrada que los esquemas v1."""

import math
from datetime import date, datetime, time
from typing import Any
from uuid import UUID

from pydantic import Field, model_validator
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.value_objects.worklog_dates import validate_worklog_dates

from routers.v2.base_schemas import V2Model

# Cantidad maxima por plus por unidad (#548, R-TUR-17)
MAX_PLUS_QUANTITY = 1000
MAX_PLUS_QUANTITY_KEYS = 50


def validate_plus_quantities(extra_data: dict | None) -> None:
    """`extra_data.cantidades`, si viene (no null), es {plus: numero} con numero finito en [0, MAX_PLUS_QUANTITY].

    Un bool, una cadena, una lista o un valor no finito se rechaza (#548, R-TUR-17).
    """
    if not isinstance(extra_data, dict):
        return
    cantidades = extra_data.get("cantidades")
    if cantidades is None:
        return
    if not isinstance(cantidades, dict):
        raise ValueError("cantidades debe ser un objeto {plus: cantidad}")
    if len(cantidades) > MAX_PLUS_QUANTITY_KEYS:
        raise ValueError(f"cantidades admite como maximo {MAX_PLUS_QUANTITY_KEYS} pluses")
    for plus, cantidad in cantidades.items():
        if isinstance(cantidad, bool) or not isinstance(cantidad, (int, float)):
            raise ValueError(f"La cantidad del plus '{plus}' debe ser un numero finito")
        # isfinite solo con float: con un int enorme math.isfinite lanza OverflowError (500 en vez de 422)
        if isinstance(cantidad, float) and not math.isfinite(cantidad):
            raise ValueError(f"La cantidad del plus '{plus}' debe ser un numero finito")
        if not 0 <= cantidad <= MAX_PLUS_QUANTITY:
            raise ValueError(f"La cantidad del plus '{plus}' debe estar entre 0 y {MAX_PLUS_QUANTITY}")


class WorkLogBaseIn(V2Model):
    """Campos comunes de las altas. Los importes los calcula siempre el servidor (R-TUR-17, R-TUR-18)."""

    type: str
    start_date: date
    end_date: date
    start_time: time | None = None
    end_time: time | None = None
    duration: float | None = Field(None, ge=0)
    extra_data: dict[str, Any] | None = Field(default={})
    description: str | None = None
    company_id: UUID | None = None

    @model_validator(mode="after")
    def _check_dates(self):
        validate_worklog_dates(self.start_date, self.end_date)
        return self

    @model_validator(mode="after")
    def _check_company(self):
        if self.company_id is None:
            raise ValueError("company_id es obligatorio")
        return self

    @model_validator(mode="after")
    def _check_plus_quantities(self):
        validate_plus_quantities(self.extra_data)
        return self


class WorkLogCreateIn(WorkLogBaseIn):
    """Alta de un turno. Un `group_id` del cliente se ignora (lo genera el backend)."""

    user_id: UUID


class WorkLogBulkCreateIn(WorkLogBaseIn):
    """Alta masiva: un turno por usuario."""

    user_ids: list[UUID] = Field(..., min_length=1, max_length=500)


class WorkLogUpdateIn(V2Model):
    """Edicion de un turno: campos opcionales. `user_id` y `company_id` solo se aceptan si no cambian."""

    type: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    duration: float | None = Field(None, ge=0)
    extra_data: dict[str, Any] | None = None
    description: str | None = None
    user_id: UUID | None = None
    company_id: UUID | None = None

    @model_validator(mode="after")
    def _check_required_not_null(self):
        # Un null explicito en un campo obligatorio del turno no es una edicion valida
        for name in ("type", "start_date", "end_date"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} no puede ser nulo")
        return self

    @model_validator(mode="after")
    def _check_dates(self):
        validate_worklog_dates(self.start_date, self.end_date)
        return self

    @model_validator(mode="after")
    def _check_plus_quantities(self):
        validate_plus_quantities(self.extra_data)
        return self


class WorkLogWarningOut(V2Model):
    """Aviso no bloqueante sobre un turno guardado (p. ej. solape con otro turno del mismo trabajador, o un plus marcado sin importe en la tarifa)."""

    code: str
    message: str
    conflicting_log_ids: list[UUID] = []
    user_id: UUID | None = None


class WorkLogOut(V2Model):
    id: UUID
    user_id: UUID
    company_id: UUID | None = None
    type: str
    start_date: date
    end_date: date
    start_time: time | None = None
    end_time: time | None = None
    duration: float | None = None
    extra_data: dict[str, Any] | None = {}
    description: str | None = None
    net_amount: float | None = None
    gross_amount: float | None = None
    group_id: UUID | None = None
    warnings: list[WorkLogWarningOut] = []
    calculation_snapshot: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class WorkLogRecalculatePreviewOut(V2Model):
    """Importe actual frente al nuevo antes de confirmar un recalculo o un cambio de tipo."""

    work_log_id: UUID
    current_net_amount: float
    current_gross_amount: float
    current_duration: float
    new_net_amount: float
    new_gross_amount: float
    new_duration: float
    apply_to_group: bool = False
    group_count: int = 1
    current_group_net_amount: float | None = None
    current_group_gross_amount: float | None = None
    new_group_net_amount: float | None = None
    new_group_gross_amount: float | None = None


def _group_uuid(log: WorkLog) -> UUID | None:
    """El grupo vive en extra_data, no es columna."""
    if not log.group_id:
        return None
    try:
        return UUID(str(log.group_id))
    except ValueError:
        return None


def work_log_out(log: WorkLog, warnings: list[dict] | None = None) -> WorkLogOut:
    """Respuesta de un turno guardado con sus avisos de solape."""
    values = {name: getattr(log, name) for name in WorkLogOut.model_fields if hasattr(log, name)}
    values["group_id"] = _group_uuid(log)
    values["warnings"] = [WorkLogWarningOut(**w) for w in (warnings or [])]
    return WorkLogOut(**values)
