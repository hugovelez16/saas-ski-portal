"""
Bloque del periodo del dashboard del manager (#233): metricas, desglose por tipo y por dia, y estadisticas por usuario.

Funciones puras sobre DashboardLogRow. Mismo calculo que el antiguo get_dashboard_summary de v1, retirado: totales en Decimal
exacto, redondeo a centimos solo al exponer, neto agrupado por trabajador y conjunto de impuestos (R-TAR-30).
"""

from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal

from src.work_log.domain.services.grouped_net_total import compute_grouped_net_total
from src.work_log.domain.value_objects.dashboard_read_models import DashboardLogRow
from src.work_log.domain.value_objects.money import round_cents, safe_decimal

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
TIPO_POR_DEFECTO = "particular"


def _sum(valores: Iterable[Decimal]) -> Decimal:
    return sum(valores, Decimal("0"))


def _horas(logs: Iterable[DashboardLogRow]) -> Decimal:
    return _sum(safe_decimal(log.duration) for log in logs)


def _bruto(logs: Iterable[DashboardLogRow]) -> Decimal:
    return _sum(safe_decimal(log.gross_amount) for log in logs)


def _neto(logs: list[DashboardLogRow]) -> Decimal:
    items = [(log.user_id, log.gross_amount, log.net_amount, log.calculation_snapshot) for log in logs]
    return compute_grouped_net_total(items)


def _tipo(log: DashboardLogRow) -> str:
    return log.type or TIPO_POR_DEFECTO


def period_metrics(logs: list[DashboardLogRow]) -> dict:
    return {
        "total_hours": float(round_cents(_horas(logs))),
        "total_net": float(_neto(logs)),
        "total_gross": float(round_cents(_bruto(logs))),
        "unique_days": len({str(log.start_date) for log in logs if log.start_date}),
        "total_logs": len(logs),
        "active_members_count": len({log.user_id for log in logs}),
    }


def type_breakdown(logs: list[DashboardLogRow], definitions: dict) -> list[dict]:
    """Un bloque por tipo, en el orden de primera aparicion; label y unit salen de worklog_definitions."""
    por_tipo: dict[str, list[DashboardLogRow]] = {}
    for log in logs:
        por_tipo.setdefault(_tipo(log), []).append(log)

    resultado = []
    for tipo, items in por_tipo.items():
        definicion = definitions.get(tipo, {})
        resultado.append({
            "type": tipo,
            "label": definicion.get("label", tipo.capitalize()),
            "unit": definicion.get("unit", "hours"),
            "hours": float(round_cents(_horas(items))),
            "net": float(_neto(items)),
            "gross": float(round_cents(_bruto(items))),
            "count": len(items),
        })
    return resultado


def daily_breakdown(logs: list[DashboardLogRow]) -> list[dict]:
    """Un bloque por fecha de inicio, ordenado por fecha (texto ISO), con el nombre del dia en espanol."""
    por_dia: dict[str, list[DashboardLogRow]] = {}
    for log in logs:
        por_dia.setdefault(str(log.start_date), []).append(log)

    resultado = []
    for fecha in sorted(por_dia):
        items = por_dia[fecha]
        dia_semana = items[0].start_date.weekday()
        resultado.append({
            "date": fecha,
            "day_of_week": dia_semana,
            "day_name": DIAS_SEMANA[dia_semana],
            "hours": float(round_cents(_horas(items))),
            "net": float(_neto(items)),
            "gross": float(round_cents(_bruto(items))),
            "count": len(items),
        })
    return resultado


def user_stats(logs: list[DashboardLogRow]) -> dict:
    """Estadisticas de un usuario en el periodo. Sin turnos, todo a cero (el neto es 0.00)."""
    horas_por_tipo: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for log in logs:
        horas_por_tipo[_tipo(log)] += safe_decimal(log.duration)
    return {
        "hours": _horas(logs),
        "gross": _bruto(logs),
        "days": {str(log.start_date) for log in logs},
        "count": len(logs),
        "types": dict(horas_por_tipo),
        "net": _neto(logs),
    }


def stats_by_user(logs: list[DashboardLogRow]) -> dict[str, dict]:
    """Estadisticas por user_id (str) de los turnos del periodo."""
    por_usuario: dict[str, list[DashboardLogRow]] = {}
    for log in logs:
        por_usuario.setdefault(log.user_id, []).append(log)
    return {uid: user_stats(items) for uid, items in por_usuario.items()}
