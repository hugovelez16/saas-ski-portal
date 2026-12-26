"""API v2: recalculo de turnos con pluses marcados sin importe en la tarifa (#564, R-TAR-31).

Autorizacion en el router (`routers.deps`, `access_policy`, R-TAR-23) y luego validacion del rango; el calculo es del caso de uso.
"""

from uuid import UUID

import access_policy
from fastapi import APIRouter, Depends, HTTPException

from routers import deps
from routers.v2 import work_log_deps as wl_deps
from routers.v2 import work_log_missing_extras_schemas as schemas
from routers.v2.work_log_scope import validate_summary_date_range

router = APIRouter(tags=["v2-work-logs"])

# Maximo de dias del rango, contando desde y hasta (R-TAR-31)
MAX_RANGE_DAYS = 366


async def _recalcular(
    *,
    company_id: UUID,
    user_id: UUID,
    body: schemas.MissingExtrasRangeIn,
    ctx: deps.AccessContext,
    use_case,
    dry_run: bool,
) -> dict:
    """Autoriza (R-TAR-23), valida el rango y calcula. El permiso se comprueba antes que el rango."""
    access_policy.can_edit_member_rates(role=ctx.role, is_managed=ctx.is_managed, is_self=user_id == ctx.user.id)
    validate_summary_date_range(body.start_date, body.end_date)
    if (body.end_date - body.start_date).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(status_code=422, detail="El periodo no puede superar 366 días")
    return await use_case.execute(
        actor_id=str(ctx.user.id),
        company_id=str(company_id),
        user_id=str(user_id),
        start_date=body.start_date,
        end_date=body.end_date,
        dry_run=dry_run,
    )


@router.post(
    "/companies/{company_id}/members/{user_id}/work-logs/recalculate-missing-extras/preview",
    response_model=schemas.MissingExtrasRecalculationOut,
)
async def preview_missing_extras_recalculation(
    company_id: UUID,
    user_id: UUID,
    body: schemas.MissingExtrasRangeIn,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER)),
    use_case=Depends(wl_deps.get_recalculate_missing_extras_use_case),
):
    """Vista previa: mismos importes que aplicar, sin escribir turnos, snapshots ni auditoria (R-TAR-31)."""
    return await _recalcular(
        company_id=company_id, user_id=user_id, body=body, ctx=ctx, use_case=use_case, dry_run=True
    )


@router.post(
    "/companies/{company_id}/members/{user_id}/work-logs/recalculate-missing-extras",
    response_model=schemas.MissingExtrasRecalculationOut,
)
async def apply_missing_extras_recalculation(
    company_id: UUID,
    user_id: UUID,
    body: schemas.MissingExtrasRangeIn,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER)),
    use_case=Depends(wl_deps.get_recalculate_missing_extras_use_case),
):
    """Aplica el recalculo (R-TAR-31). Idempotente: una segunda llamada no cambia ni audita nada (R-AUD-36)."""
    return await _recalcular(
        company_id=company_id, user_id=user_id, body=body, ctx=ctx, use_case=use_case, dry_run=False
    )
