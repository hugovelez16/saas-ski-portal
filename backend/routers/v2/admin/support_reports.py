"""Seccion Reportes de soporte de la API v2 de administracion (`/api/v2/admin/support-reports`, issue #359).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25): ninguna ruta
interna repite comprobaciones inline de PA.
"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import support_schemas

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/support-reports", response_model=support_schemas.SupportReportPageOut)
async def list_support_reports_admin(
    status: Literal["nuevo", "resuelto"] | None = None,
    type: Literal["manual", "error"] | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2_147_483_647),
    use_case=Depends(v2_deps.get_list_support_reports_use_case),
):
    total, items = await use_case.execute(status=status, type=type, limit=limit, offset=offset)
    return support_schemas.SupportReportPageOut(
        total=total,
        items=[support_schemas.SupportReportItemOut.model_validate(item) for item in items],
    )


@router.get("/support-reports/{report_id}", response_model=support_schemas.SupportReportItemOut)
async def get_support_report_admin(
    report_id: UUID,
    use_case=Depends(v2_deps.get_get_support_report_use_case),
):
    report = await use_case.execute(str(report_id))
    return support_schemas.SupportReportItemOut.model_validate(report)


@router.patch("/support-reports/{report_id}", response_model=support_schemas.SupportReportItemOut)
async def update_support_report_status_admin(
    report_id: UUID,
    body: support_schemas.SupportReportStatusIn,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_update_support_report_status_use_case),
):
    updated = await use_case.execute(actor_id=actor.id, report_id=str(report_id), status=body.status)
    return support_schemas.SupportReportItemOut.model_validate(updated)
