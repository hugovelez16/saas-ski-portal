"""API v2: preferencias push del usuario en una empresa (`/v2/companies/{company_id}/push-preferences/me`, issue #99).

Solo el propio usuario de la membresia: el destinatario sale del token y el cuerpo no admite `user_id`. Cualquier
rol de la empresa puede leer y escribir sus preferencias (`ROLE_WORKER`). El usuario sin membresia o de otra
empresa recibe 403 de `require_company`. En modo "ver como" no se escribe (R-ACC-47).
"""

from uuid import UUID

import access_policy
from access_policy import PolicyError
from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import push_deps
from routers.v2 import push_preferences_schemas as schemas

router = APIRouter(tags=["v2-push-preferences"])


def _forbid_read_only_view(ctx: deps.AccessContext) -> None:
    if ctx.is_read_only_view:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)


@router.get(
    "/companies/{company_id}/push-preferences/me",
    response_model=schemas.PushPreferencesOut,
)
async def get_push_preferences(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER)),
    use_case=Depends(push_deps.get_get_push_preferences_use_case),
):
    preferences = await use_case.execute(company_id=str(company_id), user_id=str(ctx.user.id))
    return schemas.push_preferences_out(preferences)


@router.put(
    "/companies/{company_id}/push-preferences/me",
    response_model=schemas.PushPreferencesOut,
)
async def save_push_preferences(
    company_id: UUID,
    body: schemas.PushPreferencesIn,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER)),
    use_case=Depends(push_deps.get_save_push_preferences_use_case),
):
    _forbid_read_only_view(ctx)
    preferences = await use_case.execute(
        company_id=str(company_id),
        user_id=str(ctx.user.id),
        push_enabled=body.push_enabled,
        push_work_logs=body.push_work_logs,
        push_broadcasts=body.push_broadcasts,
        quiet_hours=body.quiet_hours.model_dump() if body.quiet_hours is not None else None,
    )
    return schemas.push_preferences_out(preferences)
