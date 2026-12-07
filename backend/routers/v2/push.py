"""Suscripciones Web Push de la API v2 (`/v2/push/*`, issue #96, Web Push F1).

Las suscripciones son de usuario: el usuario sale del token y no se exige empresa activa. El modo
"ver como" (solo lectura) bloquea las escrituras en `get_verified_user`, igual que en el resto de v2.
"""

import os
import uuid
from typing import Any

import auth
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from routers.v2 import deps as v2_deps
from routers.v2 import push_schemas

router = APIRouter(prefix="/push", tags=["v2-push"])


@router.get("/vapid-public-key", response_model=push_schemas.PushVapidKeyOut)
async def get_vapid_public_key(current_user: Any = Depends(auth.get_verified_user)):
    public_key = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if not public_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Notificaciones push no configuradas",
        )
    return push_schemas.PushVapidKeyOut(public_key=public_key)


@router.post("/subscriptions", status_code=201, response_model=push_schemas.PushSubscriptionCreatedOut)
async def create_push_subscription(
    body: push_schemas.PushSubscriptionIn,
    request: Request,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_subscribe_push_use_case),
):
    user_agent = (request.headers.get("user-agent") or "")[:500] or None
    sub_id = await use_case.execute(
        user_id=str(current_user.id),
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        user_agent=user_agent,
    )
    return push_schemas.PushSubscriptionCreatedOut(id=sub_id)


@router.get("/subscriptions", response_model=list[push_schemas.PushSubscriptionOut])
async def list_push_subscriptions(
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_list_push_subscriptions_use_case),
):
    items = await use_case.execute(user_id=str(current_user.id))
    return [
        push_schemas.PushSubscriptionOut(
            id=item.id,
            user_agent=item.user_agent,
            created_at=item.created_at,
            last_success_at=item.last_success_at,
            disabled_at=item.disabled_at,
        )
        for item in items
    ]


@router.delete("/subscriptions/{subscription_id}", status_code=204)
async def delete_push_subscription(
    subscription_id: uuid.UUID,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_unsubscribe_push_use_case),
):
    await use_case.execute(user_id=str(current_user.id), subscription_id=str(subscription_id))
    return Response(status_code=204)


@router.post("/test", response_model=push_schemas.PushTestResultOut)
async def send_test_push(
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_send_test_push_use_case),
):
    result = await use_case.execute(user_id=str(current_user.id))
    return push_schemas.PushTestResultOut(**result)
