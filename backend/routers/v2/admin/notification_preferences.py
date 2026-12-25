"""API v2: preferencias de avisos de plataforma del administrador de plataforma (`/api/v2/admin/notification-preferences/me`,
issue #467).

Solo el PA que actua como tal: la guarda de la entrada (`deps.require_platform_admin`, R-EMP-45) responde 403 en modo
"ver como" (R-ACC-47) y en suplantacion no hay escrituras (R-ACC-66). El destinatario sale del token; el cuerpo no
admite `user_id`.
"""

from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import admin_notification_preferences_schemas as schemas
from routers.v2 import push_deps

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get(
    "/notification-preferences/me",
    response_model=schemas.AdminNotificationPreferencesOut,
)
async def get_admin_notification_preferences(
    user=Depends(deps.require_platform_admin),
    use_case=Depends(push_deps.get_get_admin_notification_preferences_use_case),
):
    preferences = await use_case.execute(user_id=str(user.id))
    return schemas.admin_notification_preferences_out(preferences)


@router.put(
    "/notification-preferences/me",
    response_model=schemas.AdminNotificationPreferencesOut,
)
async def save_admin_notification_preferences(
    body: schemas.AdminNotificationPreferencesIn,
    user=Depends(deps.require_platform_admin),
    use_case=Depends(push_deps.get_save_admin_notification_preferences_use_case),
):
    preferences = await use_case.execute(
        user_id=str(user.id),
        push_enabled=body.push_enabled,
        push_support_reports=body.push_support_reports,
        push_registrations=body.push_registrations,
        push_operational_alerts=body.push_operational_alerts,
        email_support_reports=body.email_support_reports,
        email_operational_alerts=body.email_operational_alerts,
        quiet_hours=body.quiet_hours.model_dump() if body.quiet_hours is not None else None,
    )
    return schemas.admin_notification_preferences_out(preferences)
