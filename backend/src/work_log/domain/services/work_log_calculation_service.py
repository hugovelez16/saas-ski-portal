"""
Servicio de Dominio: Motor de calculo de jornadas y liquidacion fiscal.
Completamente aislado de SQLAlchemy, FastAPI, Redis o librerias de infraestructura.

Es el unico motor de importes del dominio work_log (#230): `calculate_work_log` (diccionarios de crud) y
`WorkLogCalculationService.calculate` (value objects) reutilizan el mismo nucleo `_liquidate`.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from contracts import MissingWorklogUnitError, resolve_taxes

from src.work_log.domain.errors import UnknownWorkLogTypeError
from src.work_log.domain.value_objects.calculation_snapshot import CalculationSnapshot, DisplayLine
from src.work_log.domain.value_objects.money import round_cents, safe_decimal
from src.work_log.domain.value_objects.rate_definition import RateDefinition
from src.work_log.domain.value_objects.tax_configuration import TaxConfiguration
from src.work_log.domain.value_objects.work_duration import WorkDuration, compute_duration

_ONE = Decimal("1")
_HUNDRED = Decimal("100")


def resolve_worklog_type_def(defs: dict | None, work_type: Any, *, require_active: bool = True) -> dict:
    key = work_type.value if hasattr(work_type, "value") else str(work_type)
    if not isinstance(defs, dict) or key not in defs or not isinstance(defs[key], dict):
        raise UnknownWorkLogTypeError(f"El tipo de turno '{key}' no existe en la configuracion de la empresa.")
    type_def = defs[key]
    if require_active and type_def.get("is_active") is False:
        raise UnknownWorkLogTypeError(f"El tipo de turno '{key}' esta desactivado en la empresa.")
    return type_def


def get_worklog_unit(type_def: dict) -> str:
    unit = type_def.get("unit")
    if not unit:
        raise MissingWorklogUnitError("El tipo de turno no tiene unidad definida (unit)")
    return unit


@dataclass(frozen=True)
class _Liquidacion:
    amount_base: Decimal
    extras: list[tuple[str, Decimal]]
    gross_total: Decimal
    net_total: Decimal
    display_lines: list[dict[str, Any]]


def _liquidate(
    unit: str,
    duration: Decimal,
    base_rate: Decimal,
    extras: Iterable[tuple[str, Decimal, bool]],
    taxes: dict[str, Decimal],
    is_gross: bool,
) -> _Liquidacion:
    """Nucleo de importes: base, extras aplicados, bruto, neto y lineas de ticket. Solo opera con Decimal.

    `extras` son las tarifas ya seleccionadas por el turno, como (clave, valor, per_unit).
    """
    # Importe base por unidad
    if unit in ("hours", "days"):
        amount_base = round_cents(duration * base_rate)
    else:  # fixed
        amount_base = round_cents(base_rate)

    # Extras
    extras_total = Decimal("0.00")
    applied: list[tuple[str, Decimal]] = []
    for clave, valor, por_unidad in extras:
        importe = round_cents(valor * duration) if por_unidad else round_cents(valor)
        extras_total += importe
        applied.append((clave, importe))

    # Impuestos y resolucion bruto <-> neto
    total_tax_rate = sum(taxes.values(), Decimal("0"))
    if is_gross:
        gross_total = round_cents(amount_base + extras_total)
        net_total = round_cents(gross_total * (_ONE - total_tax_rate))
    else:
        net_total = round_cents(amount_base + extras_total)
        if total_tax_rate < _ONE:
            gross_total = round_cents(net_total / (_ONE - total_tax_rate))
        else:
            gross_total = net_total

    # Lineas para el ticket
    base_label = f"{float(duration)} {unit}"
    if unit == "hours":
        base_label = f"{float(round_cents(duration))}h x {float(base_rate)}€/h"
    elif unit == "days":
        base_label = f"{float(duration.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))}d x {float(base_rate)}€/d"

    lineas: list[dict[str, Any]] = [
        {
            "type": "income",
            "label": base_label if is_gross else f"{base_label} (Neto)",
            "value": float(amount_base),
        }
    ]
    lineas.extend({"type": "extra", "label": f"Extra: {clave}", "value": float(importe)} for clave, importe in applied)
    lineas.append({"type": "subtotal", "label": "Total Bruto", "value": float(gross_total)})
    for nombre, tasa in taxes.items():
        if tasa > Decimal("0"):
            tax_pct = float(round_cents(tasa * _HUNDRED))
            tax_val = round_cents(gross_total * tasa)
            lineas.append(
                {
                    "type": "tax",
                    "code": nombre,
                    "label": f"{nombre} ({tax_pct}%)",
                    "value": -float(tax_val),
                }
            )
    lineas.append({"type": "total", "label": "Total Neto", "value": float(net_total)})

    return _Liquidacion(
        amount_base=amount_base,
        extras=applied,
        gross_total=gross_total,
        net_total=net_total,
        display_lines=lineas,
    )


def calculate_work_log(
    log_data: dict,
    company_def: dict,
    user_rate: dict,
    company_tax_config: dict | None = None,
    *,
    is_gross: bool = False,
) -> dict:
    """Calcula un turno a partir de diccionarios (forma de crud). No muta sus argumentos.

    `is_gross` es el ajuste del miembro (kwarg); una clave `is_gross` dentro de `user_rate` se ignora.
    """
    unit = get_worklog_unit(company_def)
    base_rate = safe_decimal(user_rate.get("base_rate", 0))
    is_gross = bool(is_gross)
    taxes: dict[str, Decimal] = {
        nombre: safe_decimal(tasa)
        for nombre, tasa in resolve_taxes(company_tax_config, user_rate.get("tax_overrides") or {}).items()
    }
    duration = compute_duration(unit, log_data)

    opciones = log_data.get("extra_data", {}).get("opciones", {})
    extras = (
        (clave, safe_decimal(valor.get("value", 0)), valor.get("per_unit") is True)
        for clave, valor in user_rate.get("extras", {}).items()
        if opciones.get(clave) is True
    )
    nucleo = _liquidate(unit, duration, base_rate, extras, taxes, is_gross)

    snapshot = {
        "definition": company_def,
        "rate_applied": {**user_rate, "is_gross": is_gross},
        "display_lines": nucleo.display_lines,
        "calculations": {
            "base_amount": float(nucleo.amount_base),
            "extras": {clave: float(importe) for clave, importe in nucleo.extras},
            "gross": float(nucleo.gross_total),
            "net": float(nucleo.net_total),
            "duration": float(duration),
            "unit": unit,
        },
        "tax_applied": {nombre: float(tasa) for nombre, tasa in taxes.items()},
        "version": "2.3-free-taxes",
    }

    return {
        "net_amount": float(nucleo.net_total),
        "gross_amount": float(nucleo.gross_total),
        "rate_applied": float(base_rate),
        "duration": float(duration),
        "snapshot": snapshot,
    }


class WorkLogCalculationService:
    """Calcula importes brutos, netos, retenciones fiscales y snapshots estructurados."""

    @staticmethod
    def calculate(
        duration: WorkDuration,
        rate_definition: RateDefinition,
        tax_configuration: TaxConfiguration,
        options: Optional[dict[str, bool]] = None,
    ) -> CalculationSnapshot:
        unit = duration.unit.value
        opciones = options or {}
        extras = [
            (clave, extra.value, extra.per_unit)
            for clave, extra in rate_definition.extras.items()
            if opciones.get(clave) is True
        ]
        nucleo = _liquidate(
            unit,
            Decimal(str(duration.value)),
            rate_definition.base_rate,
            extras,
            dict(tax_configuration.taxes),
            rate_definition.is_gross,
        )
        return CalculationSnapshot(
            gross_amount=nucleo.gross_total,
            net_amount=nucleo.net_total,
            rate_applied=rate_definition.base_rate,
            duration=duration.value,
            display_lines=[
                DisplayLine(
                    type=linea["type"],
                    label=linea["label"],
                    value=linea["value"],
                    code=linea.get("code", ""),
                )
                for linea in nucleo.display_lines
            ],
            metadata={"unit": unit, "is_gross": rate_definition.is_gross},
            tax_applied=dict(tax_configuration.taxes),
        )
