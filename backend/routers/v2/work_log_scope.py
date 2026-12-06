"""Visibilidad de turnos y validacion del rango de fechas de la lectura v2 (#232).

Codigos HTTP, detail y orden de las comprobaciones fijados por el contrato de la API.
"""

from datetime import date, timedelta
from uuid import UUID

import access_policy
from access_policy import PolicyError
from fastapi import HTTPException

from routers import deps

COMPANY_VIEW_ROLES = (access_policy.ROLE_MANAGER, access_policy.ROLE_PLATFORM_ADMIN)

# Rango permitido para los resumenes e informes: desde 2000-01-01 hasta hoy + 730 dias
SUMMARY_MIN_DATE = date(2000, 1, 1)
SUMMARY_MAX_AHEAD_DAYS = 730


def resolve_work_log_scope(
    db,
    current_user,
    company_id: UUID | None,
    user_id: UUID | None,
    start_date: date | None,
    end_date: date | None,
) -> tuple[UUID | str | None, UUID | str | None, bool]:
    """
    Resuelve la visibilidad de turnos del usuario actual.
    Devuelve (empresa objetivo, usuario filtrado o None para todos, solo empresas activas).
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
            if ctx.role in COMPANY_VIEW_ROLES:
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


def validate_summary_date_range(start_date: date, end_date: date) -> None:
    """Valida coherencia y limites del rango de fechas para resumenes e informes."""
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date no puede ser posterior a end_date")
    max_end_date = date.today() + timedelta(days=SUMMARY_MAX_AHEAD_DAYS)
    if not (SUMMARY_MIN_DATE <= start_date <= max_end_date and SUMMARY_MIN_DATE <= end_date <= max_end_date):
        raise HTTPException(
            status_code=422,
            detail=f"Las fechas deben estar entre {SUMMARY_MIN_DATE.isoformat()} y {max_end_date.isoformat()}",
        )
