"""API v2: resumen del dashboard del manager (#233). Autorizacion con `routers.deps`; el calculo va en el caso de uso."""

from datetime import date
from uuid import UUID

import access_policy
from fastapi import APIRouter, Depends, HTTPException

from routers import deps
from routers.v2 import dashboard_schemas as schemas
from routers.v2 import work_log_read_deps as read_deps

router = APIRouter(prefix="/companies", tags=["v2-dashboard"])


@router.get("/{company_id}/dashboard-summary", response_model=schemas.DashboardSummaryOut)
async def read_dashboard_summary(
    company_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    use_case=Depends(read_deps.get_dashboard_summary_use_case),
):
    """Resumen del periodo para el gestor: metricas, desglose por tipo y dia, y fila por trabajador (activos e inactivos)."""
    try:
        return await use_case.execute(str(ctx.company_id), start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
