"""
Bloque de trabajadores del dashboard del manager (#233): una fila por miembro, activo o inactivo (R-TUR-29).

Respeta el orden de la lista de miembros (sort_order y joined_at, lo fija el puerto). Las estadisticas del periodo
vienen de period_block.stats_by_user; un miembro sin turnos en el periodo queda a cero.
"""

from src.work_log.domain.services.dashboard_period_block import stats_by_user, user_stats
from src.work_log.domain.value_objects.dashboard_read_models import DashboardLogRow, DashboardMemberRow
from src.work_log.domain.value_objects.money import round_cents


def workers_summary(members: list[DashboardMemberRow], period_logs: list[DashboardLogRow]) -> list[dict]:
    por_usuario = stats_by_user(period_logs)
    resultado = []
    for member in members:
        stats = por_usuario.get(member.user_id) or user_stats([])
        resultado.append({
            "user_id": member.user_id,
            "first_name": member.first_name,
            "last_name": member.last_name,
            "email": member.email,
            "role": member.role,
            "sort_order": member.sort_order,
            "is_active": member.is_active,
            "total_hours": float(round_cents(stats["hours"])),
            "total_net": float(stats["net"]),
            "total_gross": float(round_cents(stats["gross"])),
            "unique_days": len(stats["days"]),
            "logs_count": stats["count"],
            "types_breakdown": {tipo: float(round_cents(horas)) for tipo, horas in stats["types"].items()},
        })
    return resultado
