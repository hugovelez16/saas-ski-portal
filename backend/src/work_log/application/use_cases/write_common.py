"""Auxiliares compartidos por los casos de uso de escritura de turnos (#231). Sin clases UseCase."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.errors import MissingRateError
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort
from src.work_log.domain.services.overlap import OVERLAP_MESSAGE, find_overlaps
from src.work_log.domain.services.work_log_calculation_service import get_worklog_unit
from src.work_log.domain.value_objects.money import safe_decimal

MSG_NO_ACTIVE_MEMBERSHIP = "El usuario no tiene una membresia activa en esta empresa"
MSG_WORK_LOG_NOT_FOUND = "Work log not found"

MISSING_EXTRA_RATE_CODE = "missing_extra_rate"

_OVERLAP_FIELDS = ("id", "start_date", "end_date", "start_time", "end_time")
_CALCULATED_KEYS = ("net_amount", "gross_amount", "rate_applied", "duration")


@dataclass(frozen=True)
class WorkLogWriteResult:
    log: WorkLog
    warnings: list[dict]


def adjust_end_date_for_midnight(data: dict, type_def: dict) -> bool:
    """Un turno por horas cuya hora de fin es menor que la de inicio acaba al dia siguiente. Devuelve si ajusto."""
    if get_worklog_unit(type_def) == "hours" and data.get("start_time") and data.get("end_time"):
        if data["end_time"] < data["start_time"]:
            data["end_date"] = data["start_date"] + timedelta(days=1)
            return True
    return False


def rate_is_missing(type_rate: dict) -> bool:
    return safe_decimal(type_rate.get("base_rate", 0)) <= Decimal("0")


def ensure_rate(type_rate: dict, message: str) -> None:
    """R-TUR-14: sin tarifa base positiva no se puede calcular el turno."""
    if rate_is_missing(type_rate):
        raise MissingRateError(message)


def drop_calculated_keys(data: dict) -> None:
    """Los importes los fija el motor del servidor, nunca el cliente (R-TUR-17, R-TUR-18)."""
    for key in _CALCULATED_KEYS:
        data.pop(key, None)


async def overlap_warnings(repo: WorkLogRepositoryPort, log: WorkLog, *, with_user_id: bool = False) -> list[dict]:
    """Avisos de solape (T7) de un turno guardado con otros del mismo usuario y empresa. Solo avisa, nunca rechaza."""
    others = await repo.list_overlap_candidates(log)
    conflicting = find_overlaps(
        {f: getattr(log, f) for f in _OVERLAP_FIELDS}, [{f: getattr(o, f) for f in _OVERLAP_FIELDS} for o in others]
    )
    if not conflicting:
        return []
    return [
        {
            "code": "overlap",
            "message": OVERLAP_MESSAGE,
            "conflicting_log_ids": conflicting,
            "user_id": log.user_id if with_user_id else None,
        }
    ]


def missing_extra_warnings(log: WorkLog, *, with_user_id: bool = False) -> list[dict]:
    """Avisos de plus marcado sin importe en la tarifa (R-TAR-18, #554), leidos del snapshot guardado."""
    snapshot = log.calculation_snapshot if isinstance(log.calculation_snapshot, dict) else {}
    faltantes = snapshot.get("missing_extras")
    if not isinstance(faltantes, list):
        return []
    return [
        {
            "code": MISSING_EXTRA_RATE_CODE,
            "message": f"El plus '{nombre}' no tiene importe en la tarifa y no se ha sumado al turno",
            "conflicting_log_ids": [],
            "user_id": log.user_id if with_user_id else None,
        }
        for nombre in faltantes
    ]


async def owner_name(user_repo: UserRepositoryPort, user_id: str) -> str:
    """Nombre completo del propietario de un turno, o su id si ya no existe."""
    user = await user_repo.get_by_id(str(user_id))
    return f"{user.first_name} {user.last_name}" if user else str(user_id)


def apply_update(log: WorkLog, new_data: dict, calc: dict | None) -> None:
    """Vuelca en la entidad los campos editados y, si hubo recalculo, importes, duracion y snapshot."""
    for key, value in new_data.items():
        setattr(log, key, value)
    if calc is not None:
        log.net_amount = calc["net_amount"]
        log.gross_amount = calc["gross_amount"]
        log.duration = calc["duration"]
        log.calculation_snapshot = calc["snapshot"]
