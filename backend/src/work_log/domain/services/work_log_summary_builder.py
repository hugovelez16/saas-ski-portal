"""
Construye el dict del resumen de turnos a partir de las filas crudas de los agregados (#232).

Produce el contrato del resumen de turnos: claves, tipos (float/int/str), fechas en ISO y user_id
en str. Los importes netos se recalculan por grupo con `compute_grouped_net_total`
(R-TAR-27, R-TAR-30).
"""

from collections import defaultdict
from datetime import date
from typing import Any

from src.work_log.domain.services.grouped_net_total import compute_grouped_net_total
from src.work_log.domain.value_objects.work_log_read_models import SummaryRows


def _net_by_group(items: list[tuple[Any, Any, Any, Any]]) -> float:
    return float(compute_grouped_net_total(items))


def build_work_log_summary(rows: SummaryRows, start_date: date, end_date: date) -> dict:
    """Resumen del rango: totales, por tipo, por dia y por usuario, con netos agrupados por impuestos."""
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
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "totals": {
            "logs_count": int(count or 0),
            "total_hours": float(hours or 0),
            "total_net": _net_by_group(all_items),
            "total_gross": float(gross_total or 0),
            "unique_days": int(unique_days or 0),
            "active_users": int(active_users or 0),
        },
        "by_type": [
            {
                "type": row[0],
                "logs_count": int(row[1] or 0),
                "hours": float(row[2] or 0),
                "net": _net_by_group(by_type.get(row[0], [])),
                "gross": float(row[4] or 0),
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
