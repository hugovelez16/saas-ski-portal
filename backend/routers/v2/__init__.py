"""API v2 del area empresa. Empresa y vistas (PR-17); membresias y tarifas (PR-18)."""

from fastapi import APIRouter

from routers.v2 import (
    admin,
    assistant,
    auth,
    calendar_feed,
    companies,
    daily_report,
    dashboard,
    invitations,
    me,
    members,
    modules,
    notification_settings,
    notifications,
    oauth,
    push,
    push_preferences,
    support,
    usage,
    users,
    work_log_missing_extras,
    work_logs,
    work_logs_read,
)

router = APIRouter(prefix="/v2")
router.include_router(admin.router)
router.include_router(auth.router)
router.include_router(oauth.router)
router.include_router(assistant.router)
router.include_router(me.router)
router.include_router(calendar_feed.me_router)
router.include_router(calendar_feed.feed_router)
router.include_router(users.router)
router.include_router(companies.router)
router.include_router(members.router)
router.include_router(invitations.router)
router.include_router(modules.router)
router.include_router(work_logs_read.router)
router.include_router(work_logs.router)
router.include_router(work_log_missing_extras.router)
router.include_router(daily_report.router)
router.include_router(dashboard.router)
router.include_router(support.router)
router.include_router(push.router)
router.include_router(notification_settings.router)
router.include_router(push_preferences.router)
router.include_router(notifications.router)
router.include_router(usage.router)


@router.get("/ping", tags=["v2"])
def ping():
    """Comprobacion de montaje de v2 (unica ruta publica de v2)."""
    return {"status": "ok", "version": "v2"}
