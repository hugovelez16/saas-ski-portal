"""
Pluses del turno en el dominio work_log: modo por unidad (R-TAR-17), plus activados sin tarifa (R-TAR-18),
cantidades por plus (R-TAR-20, #548), importes, detalle y lineas de ticket.

Modulo de dominio puro: sin SQLAlchemy, FastAPI, Redis ni infraestructura. Lo usa el motor
`work_log_calculation_service`, que reexporta sus funciones publicas.
"""

import math
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from src.work_log.domain.value_objects.money import round_cents

_ONE = Decimal("1")


def per_unit_options(type_def: dict) -> frozenset[str]:
    """Nombres de los plus del tipo de turno con modo por unidad (R-TAR-17).

    Tolera cadenas antiguas (fijas), None, ausencia de options y elementos que no son objetos validos.
    """
    options = type_def.get("options") if isinstance(type_def, dict) else None
    if not isinstance(options, list):
        return frozenset()
    return frozenset(
        option["name"]
        for option in options
        if isinstance(option, dict) and isinstance(option.get("name"), str) and option.get("per_unit") is True
    )


def missing_extra_rates(opciones: dict, extras: dict) -> list[str]:
    """Plus marcados en el turno (`opciones[nombre] is True`) sin importe usable en la tarifa (R-TAR-18, #554).

    Falta si no hay entrada en `extras`, si la entrada no es un dict, si no tiene "value" o si su value es None.
    Devuelve los nombres ordenados. Tolera opciones y extras None o no dict.
    """
    if not isinstance(opciones, dict):
        return []
    if not isinstance(extras, dict):
        extras = {}
    return sorted(
        nombre
        for nombre, marcado in opciones.items()
        if marcado is True and not (isinstance(extras.get(nombre), dict) and extras[nombre].get("value") is not None)
    )


def plus_quantities(extra_data: Any) -> dict[str, Decimal]:
    """Cantidades por plus de `extra_data.cantidades` = {plus: numero} (#548, R-TAR-20).

    Tolera None y no dict. Solo cuenta cada clave str con valor int o float (no bool), finito y >= 0;
    lo demas se ignora y el plus usa la duracion del turno.
    """
    if not isinstance(extra_data, dict):
        return {}
    cantidades = extra_data.get("cantidades")
    if not isinstance(cantidades, dict):
        return {}
    resultado: dict[str, Decimal] = {}
    for clave, valor in cantidades.items():
        if not isinstance(clave, str) or isinstance(valor, bool) or not isinstance(valor, (int, float)):
            continue
        if (isinstance(valor, float) and not math.isfinite(valor)) or valor < 0:
            continue
        resultado[clave] = Decimal(str(valor))
    return resultado


def snapshot_type_def(definition: dict, rate_applied: Any) -> dict:
    """Definicion de tipo para recalcular un turno con su snapshot guardado (R-TUR-19, R-TAR-17).

    Los snapshots anteriores a #484 guardan las opciones como cadenas y el modo por unidad en
    rate_applied["extras"][plus]["per_unit"]. Si la definicion ya usa objetos o rate_applied no trae
    per_unit, devuelve definition tal cual. Si no, devuelve una copia con options como objetos
    {"name", "per_unit"}; la entrada no se muta.
    """
    if not isinstance(definition, dict):
        return definition
    options = definition.get("options")
    if isinstance(options, list) and any(isinstance(option, dict) for option in options):
        return definition
    extras = rate_applied.get("extras") if isinstance(rate_applied, dict) else None
    if not isinstance(extras, dict):
        extras = {}
    if not any(isinstance(extra, dict) and "per_unit" in extra for extra in extras.values()):
        return definition

    def modo(nombre: str) -> bool:
        extra = extras.get(nombre)
        return isinstance(extra, dict) and extra.get("per_unit") is True

    nuevas: list[dict[str, Any]] = []
    if isinstance(options, list):
        nuevas = [{"name": option, "per_unit": modo(option)} for option in options if isinstance(option, str)]
    nombres = {option["name"] for option in nuevas}
    nuevas.extend(
        {"name": nombre, "per_unit": modo(nombre)}
        for nombre, extra in extras.items()
        if nombre not in nombres and isinstance(extra, dict) and "per_unit" in extra
    )
    return {**definition, "options": nuevas}


def _eur(importe: Decimal) -> str:
    return f"{round_cents(importe):.2f}€"


def _qty(cantidad: Decimal) -> str:
    """Cantidad sin ceros sobrantes: 2, 0.5, 1.25."""
    return format(cantidad.normalize(), "f")


def _etiqueta_plus(clave: str, detalle: dict[str, Any]) -> str:
    """Linea de ticket de un plus (#548, R-TAR-17): por unidad muestra cantidad x precio = importe; fijo, el importe."""
    if detalle["mode"] == "por_unidad":
        return f"Plus {clave}: {_qty(detalle['quantity'])} x {_eur(detalle['unit_price'])} = {_eur(detalle['amount'])}"
    return f"Plus {clave}: fijo {_eur(detalle['amount'])}"


def liquidate_extras(
    extras: Iterable[tuple[str, Decimal, bool, Decimal | None]], duration: Decimal
) -> tuple[Decimal, list[tuple[str, Decimal]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Importes de los plus activados (R-TAR-17, #548): total, (clave, importe), detalle y lineas de ticket.

    `extras` son (clave, valor, per_unit, cantidad). Por unidad: valor x cantidad; sin cantidad, la duracion.
    Fijo: valor, con quantity 1. La cantidad solo cuenta para los plus por unidad.
    """
    total = Decimal("0.00")
    applied: list[tuple[str, Decimal]] = []
    detalle: dict[str, dict[str, Any]] = {}
    for clave, valor, por_unidad, cantidad in extras:
        if por_unidad:
            usada = cantidad if cantidad is not None else duration
            modo = "por_unidad"
            importe = round_cents(valor * usada)
        else:
            usada = _ONE
            modo = "fijo"
            importe = round_cents(valor)
        total += importe
        applied.append((clave, importe))
        detalle[clave] = {"mode": modo, "unit_price": valor, "quantity": usada, "amount": importe}
    lineas = [
        {"type": "extra", "label": _etiqueta_plus(clave, detalle[clave]), "value": float(importe)}
        for clave, importe in applied
    ]
    return total, applied, detalle, lineas
