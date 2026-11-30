from datetime import date, timedelta
from uuid import UUID

import access_policy
import auth
import crud
import models
import schemas
from access_policy import PolicyError
from database import get_db
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from routers import deps

router = APIRouter(prefix="/work-logs", tags=["work-logs"])

_COMPANY_VIEW_ROLES = (access_policy.ROLE_MANAGER, access_policy.ROLE_PLATFORM_ADMIN)

# Rango permitido para GET /work-logs/summary: desde 2000-01-01 hasta hoy + 730 dias
_SUMMARY_MIN_DATE = date(2000, 1, 1)
_SUMMARY_MAX_AHEAD_DAYS = 730


def record_impersonation_audit(db: Session, current_user: models.User, action: str, extra_data: dict = None):
    """Retirada (R-AUD-26): las escrituras de turnos durante suplantacion ya no se registran."""
    return None


def _resolve_work_log_scope(
    db: Session,
    current_user: models.User,
    company_id: UUID | None,
    user_id: UUID | None,
    start_date: date | None,
    end_date: date | None,
) -> tuple[UUID | None, UUID | None, bool]:
    """
    Resuelve la visibilidad de turnos del usuario actual.
    Devuelve (empresa objetivo, usuario filtrado o None para todos, solo empresas activas).
    Compartido por GET /work-logs y GET /work-logs/summary.
    """
    only_active_companies = False

    if deps.acting_platform_admin(current_user):
        # Admin can do anything
        target_company_id = company_id or getattr(current_user, "active_company_id", None)
        if user_id:
            final_user_id = user_id
        elif not company_id and not start_date and not end_date:
            final_user_id = current_user.id  # Default to self if ABSOLUTELY no filters
        else:
            final_user_id = None
    else:
        effective_company_id = company_id or getattr(current_user, "active_company_id", None)
        if effective_company_id:
            ctx = deps.authorize(db, current_user, effective_company_id, min_role=access_policy.ROLE_WORKER)
            target_company_id = ctx.company_id
            if ctx.role in _COMPANY_VIEW_ROLES:
                final_user_id = user_id  # None: todos los usuarios de la empresa
            elif user_id and user_id != current_user.id:
                raise PolicyError(403, access_policy.MSG_FORBIDDEN)
            else:
                final_user_id = current_user.id
        else:
            target_company_id = None
            if user_id and user_id != current_user.id:
                raise PolicyError(403, access_policy.MSG_FORBIDDEN)
            final_user_id = current_user.id
            only_active_companies = True

    return target_company_id, final_user_id, only_active_companies


@router.get("", response_model=list[schemas.WorkLogResponse])
def read_work_logs(
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=2000),  # Tope [P-12]: las sumas se piden a /work-logs/summary
    user_id: UUID = None,  # Optional filter via query param
    company_id: UUID = None,  # Optional filter via query param
    start_date: date = None,
    end_date: date = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """
    Retrieve work logs.
    Users can only see their own. Managers (and platform admins) see the whole company and can filter by user_id.
    El parte diario de empresa para el worker es GET /companies/{id}/daily-report.
    La cabecera X-Total-Count indica el total de turnos que cumplen los filtros (sin skip/limit).
    """
    target_company_id, final_user_id, only_active_companies = _resolve_work_log_scope(
        db, current_user, company_id, user_id, start_date, end_date
    )

    filters = {
        "user_id": str(final_user_id) if final_user_id else None,
        "company_id": str(target_company_id) if target_company_id else None,
        "start_date": start_date,
        "end_date": end_date,
        "only_active_companies": only_active_companies,
    }
    work_logs = crud.get_work_logs(db, skip=skip, limit=limit, **filters)
    response.headers["X-Total-Count"] = str(crud.count_work_logs(db, **filters))
    return work_logs


def _validate_summary_date_range(start_date: date, end_date: date) -> None:
    """Valida coherencia y limites del rango de fechas para resumenes e informes."""
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date no puede ser posterior a end_date")
    max_end_date = date.today() + timedelta(days=_SUMMARY_MAX_AHEAD_DAYS)
    if not (
        _SUMMARY_MIN_DATE <= start_date <= max_end_date and _SUMMARY_MIN_DATE <= end_date <= max_end_date
    ):
        raise HTTPException(
            status_code=422,
            detail=f"Las fechas deben estar entre {_SUMMARY_MIN_DATE.isoformat()} y {max_end_date.isoformat()}",
        )


@router.get("/summary", response_model=schemas.WorkLogSummaryResponse)
def get_work_logs_summary(
    start_date: date,
    end_date: date,
    company_id: UUID | None = None,
    user_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """
    Agregados de turnos en un rango de fechas: totales, por tipo, por dia y por usuario.
    Misma visibilidad que GET /work-logs: los workers solo obtienen sus propios datos.
    """
    _validate_summary_date_range(start_date, end_date)

    target_company_id, final_user_id, only_active_companies = _resolve_work_log_scope(
        db, current_user, company_id, user_id, start_date, end_date
    )
    if target_company_id is None and deps.acting_platform_admin(current_user):
        # Sin empresa el PA agregaria toda la plataforma (con importes y emails): se exige empresa explicita
        raise HTTPException(status_code=422, detail="company_id es obligatorio para el administrador de plataforma")

    summary = crud.get_work_log_summary(
        db,
        company_id=str(target_company_id) if target_company_id else None,
        user_id=str(final_user_id) if final_user_id else None,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=only_active_companies,
    )
    return schemas.WorkLogSummaryResponse(**summary)


@router.get("/reports", response_model=schemas.WorkLogReportResponse)
def get_work_logs_report(
    start_date: date,
    end_date: date,
    company_id: UUID | None = None,
    user_id: UUID | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=2000),
    include_logs: bool = True,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """
    Datos del modulo de pago Informes (R-MOD-15, R-ACC-24): devuelve el resumen y las filas
    paginadas exigiendo suscripcion vigente al modulo 'reports' en la empresa (salvo PA actuando).
    """
    _validate_summary_date_range(start_date, end_date)

    effective_company_id = company_id or getattr(current_user, "active_company_id", None)
    if effective_company_id is None:
        if deps.acting_platform_admin(current_user):
            raise HTTPException(status_code=422, detail="company_id es obligatorio para el administrador de plataforma")
        raise PolicyError(403, access_policy.MSG_NO_ACCESS)

    ctx = deps.authorize(
        db,
        current_user,
        effective_company_id,
        min_role=access_policy.ROLE_WORKER,
        module="reports",
    )

    if ctx.role in _COMPANY_VIEW_ROLES:
        final_user_id = user_id
    elif user_id and str(user_id) != str(current_user.id):
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)
    else:
        final_user_id = current_user.id

    summary = crud.get_work_log_summary(
        db,
        company_id=str(ctx.company_id),
        user_id=str(final_user_id) if final_user_id else None,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=False,
    )

    if include_logs:
        filters = {
            "user_id": str(final_user_id) if final_user_id else None,
            "company_id": str(ctx.company_id),
            "start_date": start_date,
            "end_date": end_date,
            "only_active_companies": False,
        }
        items = crud.get_work_logs(db, skip=skip, limit=limit, **filters)
        total = crud.count_work_logs(db, **filters)
    else:
        items = []
        total = int(summary["totals"]["logs_count"])

    return schemas.WorkLogReportResponse(
        items=items,
        total=total,
        summary=schemas.WorkLogSummaryResponse(**summary),
    )


@router.get("/billing-summary", response_model=list[schemas.BillingSummaryItemResponse])
def get_billing_summary(
    company_id: UUID,
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """
    Get billing summary for a company, aggregated by user and work log type, using the PostgreSQL database function.
    Only managers of the company or platform admins can access this.
    """
    deps.authorize(db, current_user, company_id, min_role=access_policy.ROLE_MANAGER)

    from sqlalchemy import text

    query = text("""
        SELECT user_id, first_name, last_name, email, type,
               total_hours, total_net, total_gross, unique_days, logs_count,
               is_active, user_total_net
        FROM get_billing_summary(:company_id, :start_date, :end_date)
    """)
    result = db.execute(
        query, {"company_id": str(company_id), "start_date": start_date, "end_date": end_date}
    ).fetchall()

    summary = []
    for row in result:
        summary.append(
            schemas.BillingSummaryItemResponse(
                user_id=row.user_id,
                first_name=row.first_name,
                last_name=row.last_name,
                email=row.email,
                type=row.type,
                total_hours=float(row.total_hours or 0.0),
                total_net=float(row.total_net or 0.0),
                total_gross=float(row.total_gross or 0.0),
                unique_days=int(row.unique_days or 0),
                logs_count=int(row.logs_count or 0),
                is_active=bool(row.is_active),
                user_total_net=float(row.user_total_net or 0.0),
            )
        )
    return summary
