"""Seccion Meses del plan por empresa de la API v2 de administracion (issue #279).

Rutas: `GET /api/v2/admin/companies/{company_id}/plan-months` y
`PUT /api/v2/admin/companies/{company_id}/plan-months/{month}` (el mes se normaliza al dia 1).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25). En modo "ver como" esa guarda
responde 403 a toda ruta, de modo que una escritura no llega a guardar ni a auditar (R-ACC-47).
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import plan_month_schemas

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/companies/{company_id}/plan-months", response_model=list[plan_month_schemas.PlanMonthOut])
async def list_company_plan_months_admin(
    company_id: UUID,
    use_case=Depends(v2_deps.get_list_company_plan_months_use_case),
):
    rows = await use_case.execute(company_id)
    return [plan_month_schemas.plan_month_out(row) for row in rows]


@router.put("/companies/{company_id}/plan-months/{month}", response_model=plan_month_schemas.PlanMonthOut)
async def set_company_plan_month_admin(
    company_id: UUID,
    month: date,
    body: plan_month_schemas.PlanMonthIn,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_set_company_plan_month_use_case),
):
    row = await use_case.execute(
        actor_id=str(actor.id),
        company_id=str(company_id),
        month=month,
        is_active=body.is_active,
    )
    return plan_month_schemas.plan_month_out(row)
