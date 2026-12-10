"""Seccion Contadores de avisos push por empresa de la API v2 de administracion (issue #100).

Ruta: `GET /api/v2/admin/companies/{company_id}/notification-stats?from=YYYY-MM-DD&to=YYYY-MM-DD`.

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-EMP-45). En modo "ver como" esa guarda
responde 403 (R-ACC-47).
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from routers import deps
from routers.v2 import notification_stats_schemas, push_deps

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get(
    "/companies/{company_id}/notification-stats",
    response_model=notification_stats_schemas.NotificationStatsOut,
)
async def get_company_notification_stats_admin(
    company_id: UUID,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    use_case=Depends(push_deps.get_get_notification_stats_use_case),
):
    stats = await use_case.execute(company_id, from_date, to_date)
    return notification_stats_schemas.notification_stats_out(stats)
