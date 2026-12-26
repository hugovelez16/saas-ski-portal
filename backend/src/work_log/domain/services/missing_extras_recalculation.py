"""
Recalculo de turnos con un plus marcado sin importe en la tarifa (#564, R-TAR-31, R-TAR-24). Dominio puro.

Un turno es candidato si su snapshot tiene `rate_applied` y algun plus marcado en `extra_data.opciones` no
tiene importe en `rate_applied.extras` (snapshots anteriores a #554 incluidos). El recalculo conserva del
snapshot la tarifa base, los extras ya sumados, `is_gross`, `tax_applied` y la definicion; solo incorpora el
importe vigente de los pluses que faltaban.
"""

from typing import Any

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.services.plus_extras import missing_extra_rates, per_unit_options, snapshot_type_def
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log


def pending_extras(log: WorkLog) -> list[str]:
    """Pluses marcados en el turno que no tienen importe en el snapshot. [] si no hay snapshot o rate_applied."""
    snapshot = log.calculation_snapshot
    if not isinstance(snapshot, dict):
        return []
    rate_applied = snapshot.get("rate_applied")
    if not isinstance(rate_applied, dict):
        return []
    extra_data = log.extra_data if isinstance(log.extra_data, dict) else {}
    return missing_extra_rates(extra_data.get("opciones"), rate_applied.get("extras"))


def _nombres_con_modo_objeto(options: Any) -> set[str]:
    """Nombres de las opciones que ya son objeto {name, per_unit} en la definicion."""
    if not isinstance(options, list):
        return set()
    return {option["name"] for option in options if isinstance(option, dict) and isinstance(option.get("name"), str)}


def _con_modo(definition: dict, plus: str, per_unit: bool) -> dict:
    """Copia de la definicion con el plus como {name, per_unit}; quita cualquier entrada previa con ese nombre."""
    options = definition.get("options")
    resto = []
    if isinstance(options, list):
        resto = [
            option
            for option in options
            if option != plus and not (isinstance(option, dict) and option.get("name") == plus)
        ]
    return {**definition, "options": [*resto, {"name": plus, "per_unit": per_unit}]}


def recalculate_with_priced_extras(
    log: WorkLog,
    priced: dict[str, Any],
    current_type_def: dict | None,
    company_tax_config: dict | None,
) -> dict:
    """Calcula el turno con los pluses de `priced` ({plus: valor}) incorporados. Devuelve calculate_work_log.

    No muta el turno ni la definicion. Lanza las excepciones de calculate_work_log si el turno no se puede calcular.
    """
    snapshot = log.calculation_snapshot if isinstance(log.calculation_snapshot, dict) else {}
    rate_applied = snapshot.get("rate_applied") if isinstance(snapshot.get("rate_applied"), dict) else {}

    snapshot_extras = rate_applied.get("extras")
    type_rate = {
        **rate_applied,
        "extras": {
            **(snapshot_extras if isinstance(snapshot_extras, dict) else {}),
            **{plus: {"value": valor} for plus, valor in priced.items()},
        },
    }
    is_gross = bool(rate_applied.get("is_gross", False))

    tax_applied = snapshot.get("tax_applied")
    tax_config = tax_applied if isinstance(tax_applied, dict) else company_tax_config

    definition_original = snapshot.get("definition")
    if isinstance(definition_original, dict):
        # Modo por unidad: el de la definicion del snapshot si ahi es objeto; si no, el del tipo vigente (R-TAR-17)
        definition = snapshot_type_def(definition_original, rate_applied)
        con_objeto = _nombres_con_modo_objeto(definition_original.get("options"))
    else:
        definition = current_type_def if isinstance(current_type_def, dict) else {}
        con_objeto = set()

    modos_vigentes = per_unit_options(current_type_def or {})
    for plus in priced:
        if plus not in con_objeto:
            definition = _con_modo(definition, plus, plus in modos_vigentes)

    return calculate_work_log(
        log.column_values(),
        definition,
        type_rate,
        tax_config,
        is_gross=is_gross,
    )
