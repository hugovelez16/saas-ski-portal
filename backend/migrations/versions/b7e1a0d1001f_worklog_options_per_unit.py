"""options de tipos de turno a {name, per_unit} y modo por unidad fuera de los extras de tarifa

Revision ID: b7e1a0d1001f
Revises: 0a0005026760
Create Date: 2026-12-25 10:00:00.000000

R-TAR-17 (issue #484). El modo por unidad de un plus pasa a ser del tipo de turno, no de la tarifa del miembro.

Upgrade (bloquea companies y company_members con SHARE ROW EXCLUSIVE):
- `companies.worklog_definitions`: cada opcion cadena de `options` pasa a `{"name": s, "per_unit": false}`,
  conservando el orden. Los objetos ya existentes no cambian.
- `company_members.rates_config`: se quita `per_unit` de cada extra objeto de cada entrada de tarifa. El
  `value` y el resto de claves se conservan. Si algun extra tenia `per_unit` true, pasa a fijo (decision
  2026-12-25, #484) y la migracion emite un aviso con el numero de extras afectados.
- Solo se escriben las filas que cambian. No se tocan `work_logs` (R-TAR-15): los importes y los
  `calculation_snapshot` guardados no se recalculan.

Downgrade (mismo bloqueo):
- `company_members.rates_config`: en cada extra objeto con `value` se escribe `per_unit` segun el modo del
  plus en el tipo de turno de la empresa de ese miembro (true solo si el tipo lo tiene en `options` con
  `per_unit` true; false si no esta o si el tipo no existe).
- `companies.worklog_definitions`: las opciones objeto vuelven a ser su `name` (cadena).
- Los extras se escriben antes que las definiciones, porque el modo sale de las definiciones en formato objeto.
- Antes de revertir con pluses por unidad ya configurados hay que anotarlos. El modo por unidad configurado
  tras el upgrade solo sobrevive en los extras de miembros que tienen importe para ese plus; si ninguno lo
  tiene, se pierde. Un nuevo upgrade deja todos los pluses como fijos.

Tolerancia: JSON null, {}, entradas que no son objeto, `options` o `extras` que no son listas u objetos, y
elementos raros se dejan tal cual. Si `worklog_definitions` o `rates_config` no son objetos, no se tocan.

La migracion es autocontenida: no importa codigo de la app, para que sea inmutable.
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001f"
down_revision: str | Sequence[str] | None = "0a0005026760"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMPANIES = sa.table(
    "companies",
    sa.column("id"),
    sa.column("worklog_definitions", JSONB),
)
_MEMBERS = sa.table(
    "company_members",
    sa.column("user_id"),
    sa.column("company_id"),
    sa.column("rates_config", JSONB),
)
_LOCK_SQL = "LOCK TABLE companies, company_members IN SHARE ROW EXCLUSIVE MODE"


def _options_of(definition: Any) -> list[Any] | None:
    """Lista `options` de una definicion de tipo, o None si no hay una lista."""
    if isinstance(definition, dict) and isinstance(definition.get("options"), list):
        return definition["options"]
    return None


def _per_unit_names(definition: Any) -> set[str]:
    """Nombres de los plus con per_unit true en una definicion de tipo."""
    options = _options_of(definition) or []
    return {
        option["name"]
        for option in options
        if isinstance(option, dict) and isinstance(option.get("name"), str) and option.get("per_unit") is True
    }


def _upgrade_definitions(defs: Any) -> Any:
    """Cadenas de `options` a objetos {name, per_unit: false}; el resto se devuelve igual."""
    if not isinstance(defs, dict):
        return defs
    result: dict[str, Any] = {}
    for key, definition in defs.items():
        options = _options_of(definition)
        if options is not None:
            definition = {
                **definition,
                "options": [{"name": opt, "per_unit": False} if isinstance(opt, str) else opt for opt in options],
            }
        result[key] = definition
    return result


def _downgrade_definitions(defs: Any) -> Any:
    """Objetos de `options` con name string vuelven a cadenas; el resto se devuelve igual."""
    if not isinstance(defs, dict):
        return defs
    result: dict[str, Any] = {}
    for key, definition in defs.items():
        options = _options_of(definition)
        if options is not None:
            definition = {
                **definition,
                "options": [
                    opt["name"] if isinstance(opt, dict) and isinstance(opt.get("name"), str) else opt
                    for opt in options
                ],
            }
        result[key] = definition
    return result


def _strip_extra_per_unit(rates: Any) -> tuple[Any, int]:
    """Quita `per_unit` de cada extra objeto. Devuelve las tarifas nuevas y cuantos extras eran per_unit true."""
    if not isinstance(rates, dict):
        return rates, 0
    result: dict[str, Any] = {}
    per_unit_true = 0
    for tipo, entry in rates.items():
        if isinstance(entry, dict) and isinstance(entry.get("extras"), dict):
            extras: dict[str, Any] = {}
            for nombre, extra in entry["extras"].items():
                if isinstance(extra, dict) and "per_unit" in extra:
                    if extra["per_unit"] is True:
                        per_unit_true += 1
                    extra = {k: v for k, v in extra.items() if k != "per_unit"}
                extras[nombre] = extra
            entry = {**entry, "extras": extras}
        result[tipo] = entry
    return result, per_unit_true


def _write_extra_per_unit(rates: Any, definitions: dict[Any, Any], company_id: Any) -> Any:
    """Escribe `per_unit` en cada extra objeto con `value`, segun el modo del plus en el tipo de la empresa."""
    if not isinstance(rates, dict):
        return rates
    defs = definitions.get(company_id)
    result: dict[str, Any] = {}
    for tipo, entry in rates.items():
        if isinstance(entry, dict) and isinstance(entry.get("extras"), dict):
            por_unidad = _per_unit_names(defs.get(tipo)) if isinstance(defs, dict) else set()
            extras: dict[str, Any] = {}
            for nombre, extra in entry["extras"].items():
                if isinstance(extra, dict) and "value" in extra:
                    extra = {**extra, "per_unit": nombre in por_unidad}
                extras[nombre] = extra
            entry = {**entry, "extras": extras}
        result[tipo] = entry
    return result


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    bind.execute(sa.text(_LOCK_SQL))

    for company_id, defs in bind.execute(sa.select(_COMPANIES.c.id, _COMPANIES.c.worklog_definitions)).all():
        nuevas = _upgrade_definitions(defs)
        if nuevas != defs:
            bind.execute(
                _COMPANIES.update().where(_COMPANIES.c.id == company_id).values(worklog_definitions=nuevas)
            )

    fijados = 0
    for user_id, company_id, rates in bind.execute(
        sa.select(_MEMBERS.c.user_id, _MEMBERS.c.company_id, _MEMBERS.c.rates_config)
    ).all():
        nuevas, per_unit_true = _strip_extra_per_unit(rates)
        fijados += per_unit_true
        if nuevas != rates:
            bind.execute(
                _MEMBERS.update()
                .where(_MEMBERS.c.user_id == user_id, _MEMBERS.c.company_id == company_id)
                .values(rates_config=nuevas)
            )

    if fijados:
        print(
            f"[WARNING] b7e1a0d1001f: {fijados} extras con per_unit true pasan a importe fijo "
            "(el modo por unidad ahora es del tipo de turno, #484)."
        )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    bind.execute(sa.text(_LOCK_SQL))

    definitions: dict[Any, Any] = {
        company_id: defs
        for company_id, defs in bind.execute(sa.select(_COMPANIES.c.id, _COMPANIES.c.worklog_definitions)).all()
    }

    # Primero el modo por unidad en los extras, leyendo las definiciones todavia en formato objeto.
    for user_id, company_id, rates in bind.execute(
        sa.select(_MEMBERS.c.user_id, _MEMBERS.c.company_id, _MEMBERS.c.rates_config)
    ).all():
        nuevas = _write_extra_per_unit(rates, definitions, company_id)
        if nuevas != rates:
            bind.execute(
                _MEMBERS.update()
                .where(_MEMBERS.c.user_id == user_id, _MEMBERS.c.company_id == company_id)
                .values(rates_config=nuevas)
            )

    for company_id, defs in definitions.items():
        nuevas = _downgrade_definitions(defs)
        if nuevas != defs:
            bind.execute(
                _COMPANIES.update().where(_COMPANIES.c.id == company_id).values(worklog_definitions=nuevas)
            )
