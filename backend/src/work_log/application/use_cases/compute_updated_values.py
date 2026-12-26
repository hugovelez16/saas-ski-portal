"""Calculo de una edicion de turno sin persistir (compartido por edicion y vista previa de recalculo)."""

from typing import Any

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import InactiveMembershipException
from src.work_log.application.use_cases.write_common import (
    MSG_NO_ACTIVE_MEMBERSHIP,
    adjust_end_date_for_midnight,
    ensure_rate,
    owner_name,
)
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.services.work_log_calculation_service import (
    calculate_work_log,
    resolve_worklog_type_def,
    snapshot_type_def,
)


def check_update_dates(log: WorkLog, new_data: dict) -> None:
    """Una edicion parcial no puede dejar las fechas desordenadas. Solo se valida si el payload toca fechas,
    para no bloquear la edicion de otros campos en turnos antiguos."""
    if "start_date" not in new_data and "end_date" not in new_data:
        return
    start = new_data.get("start_date", log.start_date)
    end = new_data.get("end_date", log.end_date)
    if start > end:
        raise ValueError("start_date no puede ser posterior a end_date")


def recalc_inputs_changed(log: WorkLog, new_data: dict) -> bool:
    """T5: True si la edicion toca algun dato que entra en el calculo del importe (con valor distinto al guardado)."""
    for field in ("type", "start_time", "end_time", "start_date", "end_date"):
        if field in new_data and new_data[field] != getattr(log, field):
            return True
    if "extra_data" in new_data:
        new_extra = new_data["extra_data"] or {}
        old_extra = log.extra_data or {}
        if new_extra.get("opciones") != old_extra.get("opciones"):
            return True
        # #548 (R-TAR-20): la cantidad por plus entra en el importe; None o ausente cuentan como {}
        if (new_extra.get("cantidades") or {}) != (old_extra.get("cantidades") or {}):
            return True
    return False


def _sanitized_changes(log: WorkLog, changes: dict) -> dict:
    new_data = dict(changes)
    # Empresa y usuario no se pueden cambiar (R-TUR-02); `group_id` no es columna
    for key in ("user_id", "company_id", "group_id"):
        new_data.pop(key, None)
    if "extra_data" in new_data:
        # El grupo no lo controla el cliente: se conserva el del turno
        extra = dict(new_data["extra_data"] or {})
        extra.pop("group_id", None)
        if (log.extra_data or {}).get("group_id"):
            extra["group_id"] = log.extra_data["group_id"]
        new_data["extra_data"] = extra
    return new_data


async def compute_updated_values(
    *,
    log: WorkLog,
    changes: dict,
    company_repo: CompanyRepositoryPort,
    member_repo: CompanyMemberRepositoryPort,
    recalculate_with_current_rates: bool = False,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Devuelve (campos a escribir, calculo nuevo o None si la edicion no afecta al importe)."""
    new_data = _sanitized_changes(log, changes)
    merged_data = {**log.column_values(), **new_data}
    check_update_dates(log, new_data)

    # Los importes los fija el motor de calculo del servidor, nunca el cliente (R-TUR-17, R-TUR-18)
    for key in ("net_amount", "gross_amount", "duration"):
        new_data.pop(key, None)

    type_changed = "type" in new_data and new_data["type"] != log.type
    inputs_changed = recalc_inputs_changed(log, new_data)

    if not (recalculate_with_current_rates or inputs_changed):
        # R-TUR-19: solo cambian campos sin efecto en el importe (p. ej. la descripcion): el snapshot no se toca
        return new_data, None

    owner_id = str(log.user_id)
    company_id = merged_data.get("company_id")
    company = await company_repo.get_by_id(str(company_id)) if company_id else None
    defs = company.worklog_definitions or {} if company else {}
    work_type = merged_data.get("type")
    snapshot = log.calculation_snapshot or {}

    if type_changed or recalculate_with_current_rates:
        # Tarifa, definicion e impuestos vigentes: exige membresia activa (R-TUR-03)
        member = await member_repo.get_active_membership(owner_id, str(company_id)) if company_id else None
        if member is None:
            raise InactiveMembershipException(MSG_NO_ACTIVE_MEMBERSHIP)
        type_def = resolve_worklog_type_def(defs, work_type, require_active=type_changed)
        type_rate = (member.rates_config or {}).get(work_type, {})
        is_gross = bool(member.is_gross)
        tax_config = company.tax_config if company else None
    else:
        # Mismo tipo: se conservan la definicion, la tarifa y los impuestos con los que se guardo el turno.
        # Un snapshot sin esos datos (turno antiguo) cae a los vigentes.
        member = await member_repo.get_membership(owner_id, str(company_id)) if company_id else None
        snap_def = snapshot.get("definition")
        # R-TAR-17: en snapshots anteriores a #484 el modo por unidad sale de rate_applied, no de la definicion
        type_def = (
            snapshot_type_def(snap_def, snapshot.get("rate_applied"))
            if isinstance(snap_def, dict)
            else resolve_worklog_type_def(defs, work_type, require_active=False)
        )
        type_rate = snapshot.get("rate_applied")
        if isinstance(type_rate, dict):
            # R-TUR-19: el bruto/neto con el que se guardo el turno; un snapshot sin la clave cuenta como neto
            is_gross = bool(type_rate.get("is_gross", False))
        else:
            type_rate = (member.rates_config or {}).get(work_type, {}) if member else {}
            is_gross = bool(member.is_gross) if member else False
        tax_applied = snapshot.get("tax_applied")
        tax_config = tax_applied if isinstance(tax_applied, dict) else (company.tax_config if company else None)

    ensure_rate(
        type_rate,
        f"No se ha encontrado un precio (rate) configurado para el tipo '{work_type}' para este usuario.",
    )

    if adjust_end_date_for_midnight(merged_data, type_def):
        new_data["end_date"] = merged_data["end_date"]

    calc = calculate_work_log(merged_data, type_def, type_rate, tax_config, is_gross=is_gross)
    return new_data, calc


async def compute_group_values(
    *,
    logs: list[WorkLog],
    changes: dict,
    company_repo: CompanyRepositoryPort,
    member_repo: CompanyMemberRepositoryPort,
    user_repo: UserRepositoryPort,
    recalculate_with_current_rates: bool,
) -> list[tuple[WorkLog, dict, dict | None]]:
    """Calcula la edicion de todos los turnos de un grupo antes de aplicar ninguna (todo o nada).

    Un error de un turno se prefija con el nombre de su propietario, conservando la clase de la excepcion.
    """
    for log in logs:
        check_update_dates(log, changes)
    results = []
    for log in logs:
        try:
            new_data, calc = await compute_updated_values(
                log=log,
                changes=changes,
                company_repo=company_repo,
                member_repo=member_repo,
                recalculate_with_current_rates=recalculate_with_current_rates,
            )
        except InactiveMembershipException as e:
            raise InactiveMembershipException(f"{await owner_name(user_repo, log.user_id)}: {e.message}") from e
        except ValueError as e:
            e.args = (f"{await owner_name(user_repo, log.user_id)}: {e}",)
            raise
        results.append((log, new_data, calc))
    return results
