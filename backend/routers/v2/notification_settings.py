"""API v2: ajustes de avisos de turno por empresa (`/v2/companies/{company_id}/notification-settings`, issue #97).

Lectura y escritura para manager y PA (`routers.deps.require_company`). Worker y manager de otra empresa reciben
el 403 o 404 de siempre. En modo "ver como" no se lee ni se escribe (R-ACC-47).
"""

from uuid import UUID

import access_policy
from access_policy import PolicyError
from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import notification_settings_schemas as schemas
from routers.v2 import push_deps

router = APIRouter(tags=["v2-notification-settings"])


def _forbid_read_only_view(ctx: deps.AccessContext) -> None:
    if ctx.is_read_only_view:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)


@router.get(
    "/companies/{company_id}/notification-settings",
    response_model=schemas.NotificationSettingsOut,
)
async def get_notification_settings(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    use_case=Depends(push_deps.get_get_notification_settings_use_case),
):
    _forbid_read_only_view(ctx)
    settings = await use_case.execute(company_id=str(company_id))
    return schemas.notification_settings_out(settings)


@router.put(
    "/companies/{company_id}/notification-settings",
    response_model=schemas.NotificationSettingsOut,
)
async def save_notification_settings(
    company_id: UUID,
    body: schemas.NotificationSettingsIn,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    use_case=Depends(push_deps.get_save_notification_settings_use_case),
):
    _forbid_read_only_view(ctx)
    settings = await use_case.execute(
        actor_id=ctx.user.id,
        company_id=str(company_id),
        mode=body.mode,
        email_fallback=body.email_fallback,
        templates=body.templates.model_dump(),
    )
    return schemas.notification_settings_out(settings)
