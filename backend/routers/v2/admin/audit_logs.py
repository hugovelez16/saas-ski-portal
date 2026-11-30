"""Seccion Auditoria de la API v2 de administracion (`/api/v2/admin/audit-logs...`).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25): ninguna ruta
interna repite comprobaciones inline de PA.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from routers import deps
from routers.v2 import audit_schemas
from routers.v2 import deps as v2_deps

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/audit-logs", response_model=audit_schemas.AuditLogPageOut)
async def read_audit_logs_admin(
    company_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
    action: str | None = Query(None, max_length=100),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2_147_483_647),
    use_case=Depends(v2_deps.get_list_audit_logs_use_case),
):
    total, items = await use_case.execute(
        company_id=company_id,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        action=action,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    return audit_schemas.AuditLogPageOut(
        total=total, items=[audit_schemas.AuditLogItemOut.model_validate(item) for item in items]
    )


@router.get("/audit-logs/actions", response_model=list[str])
async def read_audit_actions_admin(use_case=Depends(v2_deps.get_list_audit_actions_use_case)):
    return await use_case.execute()


@router.get("/audit-logs/purge-preview", response_model=audit_schemas.AuditLogPurgePreviewOut)
async def preview_audit_purge_admin(
    before: datetime = Query(...),
    use_case=Depends(v2_deps.get_preview_audit_purge_use_case),
):
    before_utc, count = await use_case.execute(before=before)
    return audit_schemas.AuditLogPurgePreviewOut(before=before_utc, count=count)


@router.post("/audit-logs/purge", response_model=audit_schemas.AuditLogPurgeOut)
async def purge_audit_logs_admin(
    body: audit_schemas.AuditLogPurgeIn,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_purge_audit_logs_use_case),
):
    result = await use_case.execute(actor_id=actor.id, before=body.before, reason=body.reason)
    return audit_schemas.AuditLogPurgeOut(
        before=result.before, deleted_count=result.deleted_count, audit_log_id=result.audit_log_id
    )
