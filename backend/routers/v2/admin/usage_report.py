"""Informe de uso de todas las escuelas en la API v2 de administracion (#281, R-MOD-23, R-EMP-45, R-EMP-49).

Ruta: `GET /api/v2/admin/usage-report?month=YYYY-MM`. Sin `month` responde el mes en curso. Guarda unica en la
entrada del router (`deps.require_platform_admin`): manager y worker reciben 403, sin sesion 401.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query

from routers import deps
from routers.v2 import usage_deps, usage_schemas

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/usage-report", response_model=usage_schemas.UsageReportOut)
async def read_usage_report(
    month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    use_case=Depends(usage_deps.get_usage_report_use_case),
):
    """Una fila por empresa con plan, estado del mes del plan y picos del mes pedido."""
    target = date.fromisoformat(f"{month}-01") if month else None
    resolved_month, rows = await use_case.execute(target)
    return usage_schemas.usage_report_out(resolved_month, rows)
