"""API v2: difusiones del manager por empresa (`/v2/companies/{company_id}/notifications/broadcast`, issue #98, F3 push).

Solo manager de la empresa y PA actuando, con el modulo `push_notifications` activo (`routers.deps.require_company`).
En modo "ver como" responde 403, tambien para el PA (R-ACC-47). Un 429 llega del dominio (RateLimitExceededException).
"""

from uuid import UUID

import access_policy
from access_policy import PolicyError
from fastapi import APIRouter, Depends
from src.push.domain.notification_policy import MODULE_CODE

from routers import deps
from routers.v2 import notification_schemas as schemas
from routers.v2 import push_deps

router = APIRouter(tags=["v2-notifications"])


def _forbid_read_only_view(ctx: deps.AccessContext) -> None:
    if ctx.is_read_only_view:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)


@router.post(
    "/companies/{company_id}/notifications/broadcast",
    status_code=202,
    response_model=schemas.BroadcastOut,
)
async def broadcast_notification(
    company_id: UUID,
    body: schemas.BroadcastIn,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER, module=MODULE_CODE)),
    use_case=Depends(push_deps.get_broadcast_notification_use_case),
):
    _forbid_read_only_view(ctx)
    recipients = body.recipients if body.recipients == schemas.RECIPIENTS_ALL else [str(u) for u in body.recipients]
    count = await use_case.execute(
        actor_id=ctx.user.id,
        company_id=str(company_id),
        recipients=recipients,
        title=body.title,
        body=body.body,
        url=body.url,
    )
    return schemas.BroadcastOut(event_count=count)
