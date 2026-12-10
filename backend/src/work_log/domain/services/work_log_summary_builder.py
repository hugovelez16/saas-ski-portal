"""
Construye el dict del resumen de turnos a partir de las filas crudas de los agregados (#232, #339).

Produce el contrato del resumen de turnos: claves, tipos (float/int/str), fechas en ISO y user_id
en str. Los importes netos se recalculan por grupo con `compute_grouped_net_total`
(R-TAR-27, R-TAR-30).

Unidad por turno (#339): definitions[type]["unit"], por defecto "hours" (tambien para tipos sin
definicion). Con unidad hours, la duracion suma en total_hours; con days, la duracion suma en
total_days y cada dia de start_date a end_date (acotado al rango del resumen) cuenta en unique_days;
con fixed, cuenta en fixed_count. Si las filas no traen unit_items (SummaryRows antiguo), los totales
de horas, dias y unicos siguen las sumas SQL de totals.
"""

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from src.work_log.domain.services.grouped_net_total import compute_grouped_net_total
from src.work_log.domain.value_objects.work_log_read_models import SummaryRows

_UNIT_HOURS = "hours"
_UNIT_DAYS = "days"
_UNIT_FIXED = "fixed"


def _net_by_group(items: list[tuple[Any, Any, Any, Any]]) -> float:
    return float(compute_grouped_net_total(items))


def _unit_of(definitions: dict, log_type: Any) -> str:
    """Unidad del tipo segun la definicion de la empresa; tipo sin definicion cuenta como horas."""
    return (definitions.get(log_type) or {}).get("unit", _UNIT_HOURS)


def _unit_totals(unit_items: list[tuple], definitions: dict, start_date: date, end_date: date) -> dict:
    """Totales por unidad: total_hours, total_days, fixed_count y unique_days de los turnos del filtro."""
    total_hours = 0.0
    total_days = 0.0
    fixed_count = 0
    unique: set[date] = set()
    for log_type, log_start, log_end, duration in unit_items:
        unit = _unit_of(definitions, log_type)
        if unit == _UNIT_DAYS:
            total_days += float(duration or 0)
            first = max(log_start, start_date)
            last = min(log_end, end_date)
            unique.update(first + timedelta(days=offset) for offset in range((last - first).days + 1))
            continue
        if unit == _UNIT_HOURS:
            total_hours += float(duration or 0)
        elif unit == _UNIT_FIXED:
            fixed_count += 1
        unique.add(log_start)
    return {
        "total_hours": total_hours,
        "total_days": total_days,
        "fixed_count": fixed_count,
        "unique_days": len(unique),
    }


def build_work_log_summary(rows: SummaryRows, start_date: date, end_date: date) -> dict:
    """Resumen del rango: totales (por unidad, #339), por tipo, por dia y por usuario, con netos agrupados por impuestos."""
    all_items: list[tuple[Any, Any, Any, Any]] = []
    by_type: dict[Any, list[tuple[Any, Any, Any, Any]]] = defaultdict(list)
    by_day: dict[Any, list[tuple[Any, Any, Any, Any]]] = defaultdict(list)
    by_user: dict[Any, list[tuple[Any, Any, Any, Any]]] = defaultdict(list)
    for user_id, log_type, log_day, gross, net, snapshot in rows.net_items:
        item = (user_id, gross, net, snapshot)
        all_items.append(item)
        by_type[log_type].append(item)
        by_day[log_day].append(item)
        by_user[user_id].append(item)

    count, hours, _net_sql, gross_total, unique_days, active_users = rows.totals
    if rows.unit_items:
        unit = _unit_totals(rows.unit_items, rows.definitions, start_date, end_date)
    else:
        unit = {
            "total_hours": float(hours or 0),
            "total_days": 0.0,
            "fixed_count": 0,
            "unique_days": int(unique_days or 0),
        }
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "totals": {
            "logs_count": int(count or 0),
            "total_hours": unit["total_hours"],
            "total_days": unit["total_days"],
            "fixed_count": unit["fixed_count"],
            "total_net": _net_by_group(all_items),
            "total_gross": float(gross_total or 0),
            "unique_days": unit["unique_days"],
            "active_users": int(active_users or 0),
        },
        "by_type": [
            {
                "type": row[0],
                "logs_count": int(row[1] or 0),
                "hours": float(row[2] or 0),
                "net": _net_by_group(by_type.get(row[0], [])),
                "gross": float(row[4] or 0),
                "unit": _unit_of(rows.definitions, row[0]),
            }
            for row in rows.by_type
        ],
        "by_day": [
            {
                "date": row[0].isoformat(),
                "logs_count": int(row[1] or 0),
                "hours": float(row[2] or 0),
                "net": _net_by_group(by_day.get(row[0], [])),
                "gross": float(row[4] or 0),
            }
            for row in rows.by_day
        ],
        "by_user": [
            {
                "user_id": str(row[0]),
                "first_name": row[1],
                "last_name": row[2],
                "email": row[3],
                "logs_count": int(row[4] or 0),
                "hours": float(row[5] or 0),
                "net": _net_by_group(by_user.get(row[0], [])),
                "gross": float(row[7] or 0),
                "unique_days": int(row[8] or 0),
            }
            for row in rows.by_user
        ],
    }
