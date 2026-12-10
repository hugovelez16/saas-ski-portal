"""
Bloque de hoy del dashboard del manager (#233): horas y miembros con turno que cubre el dia.

El rol sale de la membresia cuando el usuario es miembro de la empresa; si no, "worker" (igual que el legado).
"""

from decimal import Decimal

from src.work_log.domain.value_objects.dashboard_read_models import DashboardLogRow, DashboardMemberRow
from src.work_log.domain.value_objects.money import round_cents, safe_decimal

ROL_POR_DEFECTO = "worker"


def today_metrics(members: list[DashboardMemberRow], today_logs: list[DashboardLogRow]) -> dict:
    roles = {member.user_id: member.role for member in members}
    por_usuario: dict[str, dict] = {}
    horas_hoy = Decimal("0")

    for log in today_logs:
        dur = safe_decimal(log.duration)
        horas_hoy += dur
        entrada = por_usuario.get(log.user_id)
        if entrada is None:
            entrada = {
                "user_id": log.user_id,
                "first_name": log.first_name,
                "last_name": log.last_name,
                "email": log.email,
                "role": ROL_POR_DEFECTO,
                "hours": Decimal("0"),
                "logs_count": 0,
            }
            por_usuario[log.user_id] = entrada
        entrada["hours"] += dur
        entrada["logs_count"] += 1

    miembros_activos = [
        {
            **entrada,
            "role": roles.get(uid, ROL_POR_DEFECTO),
            "hours": float(round_cents(entrada["hours"])),
        }
        for uid, entrada in por_usuario.items()
    ]
    return {
        "today_hours": float(round_cents(horas_hoy)),
        "today_logs_count": len(today_logs),
        "today_active_members_count": len(miembros_activos),
        "today_active_members": miembros_activos,
    }
