"""API v2: lectura de turnos (#232). Autorizacion en el router (`routers.deps`, `access_policy`); consultas en casos de uso."""

from datetime import date
from uuid import UUID

import access_policy
import auth
from access_policy import PolicyError
from database import get_db
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter

from routers import deps
from routers.v2 import work_log_read_deps as read_deps
from routers.v2 import work_log_read_schemas as read_schemas
from routers.v2 import work_log_schemas as wl_schemas
from routers.v2.work_log_scope import COMPANY_VIEW_ROLES, resolve_work_log_scope, validate_summary_date_range

router = APIRouter(prefix="/work-logs", tags=["v2-work-logs"])

MSG_PA_SIN_EMPRESA = "company_id es obligatorio para el administrador de plataforma"


def _filtro(target_company_id, final_user_id, start_date, end_date, only_active_companies: bool) -> WorkLogFilter:
    return WorkLogFilter(
        company_id=str(target_company_id) if target_company_id else None,
        user_id=str(final_user_id) if final_user_id else None,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=only_active_companies,
    )


@router.get("", response_model=list[wl_schemas.WorkLogOut])
async def list_work_logs(
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=2000),  # Tope [P-12]: las sumas se piden a /work-logs/summary
    user_id: UUID | None = None,
    company_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(read_deps.get_list_work_logs_use_case),
):
    """
    Turnos paginados. Los workers solo ven los suyos; manager y PA ven la empresa y filtran por user_id.
    La cabecera X-Total-Count indica el total de turnos que cumplen los filtros (sin skip/limit).
    """
    target_company_id, final_user_id, only_active_companies = resolve_work_log_scope(
        db, current_user, company_id, user_id, start_date, end_date
    )
    f = _filtro(target_company_id, final_user_id, start_date, end_date, only_active_companies)
    items, total = await use_case.execute(f, skip, limit)
    response.headers["X-Total-Count"] = str(total)
    return [wl_schemas.work_log_out(log) for log in items]


@router.get("/summary", response_model=read_schemas.WorkLogSummaryOut)
async def get_work_log_summary(
    start_date: date,
    end_date: date,
    company_id: UUID | None = None,
    user_id: UUID | None = None,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(read_deps.get_work_log_summary_use_case),
):
    """
    Agregados de turnos en un rango de fechas: totales, por tipo, por dia y por usuario.
    Misma visibilidad que GET /v2/work-logs: los workers solo obtienen sus propios datos.
    """
    validate_summary_date_range(start_date, end_date)

    target_company_id, final_user_id, only_active_companies = resolve_work_log_scope(
        db, current_user, company_id, user_id, start_date, end_date
    )
    if target_company_id is None and deps.acting_platform_admin(current_user):
        # Sin empresa el PA agregaria toda la plataforma (con importes y emails): se exige empresa explicita
        raise HTTPException(status_code=422, detail=MSG_PA_SIN_EMPRESA)

    f = _filtro(target_company_id, final_user_id, start_date, end_date, only_active_companies)
    return await use_case.execute(f)


@router.get("/reports", response_model=read_schemas.WorkLogReportOut)
async def get_work_log_report(
    start_date: date,
    end_date: date,
    company_id: UUID | None = None,
    user_id: UUID | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=2000),
    include_logs: bool = True,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(read_deps.get_work_log_report_use_case),
):
    """
    Datos del modulo de pago Informes (R-MOD-15, R-ACC-24): resumen y filas paginadas,
    exigiendo suscripcion vigente al modulo 'reports' en la empresa (salvo PA actuando).
    """
    validate_summary_date_range(start_date, end_date)

    effective_company_id = company_id or getattr(current_user, "active_company_id", None)
    if effective_company_id is None:
        if deps.acting_platform_admin(current_user):
            raise HTTPException(status_code=422, detail=MSG_PA_SIN_EMPRESA)
        raise PolicyError(403, access_policy.MSG_NO_ACCESS)

    ctx = deps.authorize(
        db,
        current_user,
        effective_company_id,
        min_role=access_policy.ROLE_WORKER,
        module="reports",
    )

    if ctx.role in COMPANY_VIEW_ROLES:
        final_user_id = user_id
    elif user_id and str(user_id) != str(current_user.id):
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)
    else:
        final_user_id = current_user.id

    f = _filtro(ctx.company_id, final_user_id, start_date, end_date, only_active_companies=False)
    items, total, summary = await use_case.execute(f, skip, limit, include_logs)
    return read_schemas.WorkLogReportOut(
        items=[wl_schemas.work_log_out(log) for log in items],
        total=total,
        summary=read_schemas.WorkLogSummaryOut.model_validate(summary),
    )


@router.get("/billing-summary", response_model=list[read_schemas.BillingSummaryItemOut])
async def get_billing_summary(
    company_id: UUID,
    start_date: date,
    end_date: date,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(read_deps.get_billing_summary_use_case),
):
    """
    Facturacion por usuario y tipo de la empresa en el rango. Solo gestores de la empresa o PA.
    """
    deps.authorize(db, current_user, company_id, min_role=access_policy.ROLE_MANAGER)

    filas = await use_case.execute(str(company_id), start_date, end_date)
    return [read_schemas.BillingSummaryItemOut.model_validate(fila) for fila in filas]
