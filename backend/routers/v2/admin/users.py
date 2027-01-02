"""Seccion Usuarios y suplantacion de la API v2 de administracion (`/api/v2/admin/users...`).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25): ninguna ruta
interna repite comprobaciones inline de PA.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from src.company.application.use_cases.list_user_companies import ListUserCompaniesUseCase

from routers import deps
from routers.v2 import auth_deps, auth_schemas, schemas, user_schemas
from routers.v2 import deps as v2_deps
from routers.v2.auth_cookies import apply_auth_cookies

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/users", response_model=list[user_schemas.UserOut])
async def list_users_admin(skip: int = 0, limit: int = 100, use_case=Depends(v2_deps.get_list_users_use_case)):
    users = await use_case.execute(skip=skip, limit=limit)
    return [user_schemas.user_out(user) for user in users]


@router.post("/users", response_model=user_schemas.UserOut)
async def create_user_admin_route(
    body: user_schemas.UserCreateIn,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_create_user_use_case),
):
    user = await use_case.execute(
        actor_id=str(actor.id),
        email=body.email,
        first_name=body.first_name,
        last_name=body.last_name,
        company_id=str(body.company_id) if body.company_id else None,
        send_email=body.send_email,
        confirm_over_limit=body.confirm_over_limit,
    )
    return user_schemas.user_out(user)


@router.get("/users/{user_id}", response_model=user_schemas.UserOut)
async def read_user_admin(user_id: UUID, use_case=Depends(v2_deps.get_get_user_use_case)):
    user = await use_case.execute(user_id=str(user_id), actor_can_manage=True)
    return user_schemas.user_out(user)


@router.put("/users/{user_id}", response_model=user_schemas.UserOut)
async def update_user_admin_route(
    user_id: UUID,
    body: user_schemas.UserUpdateIn,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_update_user_use_case),
):
    user = await use_case.execute(
        actor_id=str(actor.id), user_id=str(user_id), changes=body.model_dump(exclude_unset=True)
    )
    return user_schemas.user_out(user)


@router.put("/users/{user_id}/status")
async def toggle_user_status_admin_route(
    user_id: UUID,
    is_active: bool,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_set_user_status_use_case),
):
    user = await use_case.execute(actor_id=str(actor.id), user_id=str(user_id), is_active=is_active)
    return {"message": "Status updated", "is_active": user.is_active}


@router.post("/users/{user_id}/reset-password-email")
async def reset_password_email_admin_route(
    user_id: UUID,
    use_case=Depends(v2_deps.get_reset_user_password_use_case),
):
    """Administrador de plataforma: marca el cambio de contrasena obligatorio y envia el correo de restablecimiento."""
    await use_case.execute(user_id=str(user_id))
    return {"message": "Password reset and email sent"}


@router.post("/users/{user_id}/reset-2fa")
async def reset_2fa_admin_route(
    user_id: UUID,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(v2_deps.get_reset_user_two_factor_use_case),
):
    """Administrador de plataforma: desactiva el 2FA y revoca las sesiones activas del usuario."""
    await use_case.execute(actor_id=str(actor.id), user_id=str(user_id))
    return {"message": "2FA reset"}


@router.get("/users/{user_id}/sessions", response_model=list[auth_schemas.AdminSessionOut])
async def list_user_sessions_admin_route(
    user_id: UUID,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(auth_deps.get_admin_list_user_sessions_use_case),
):
    """Administrador de plataforma: lista todas las sesiones del usuario, incluidas las revocadas y caducadas (#745)."""
    sessions = await use_case.execute(actor_id=str(actor.id), user_id=str(user_id))
    return [auth_schemas.admin_session_out(session) for session in sessions]


@router.delete("/users/{user_id}/sessions", response_model=auth_schemas.SessionsRevokedOut)
async def revoke_all_user_sessions_admin_route(
    user_id: UUID,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(auth_deps.get_admin_revoke_user_sessions_use_case),
):
    """Administrador de plataforma: revoca todas las sesiones vivas del usuario (#745)."""
    revoked_count = await use_case.execute(actor_id=str(actor.id), user_id=str(user_id))
    return auth_schemas.SessionsRevokedOut(message="Sesiones revocadas", revoked_count=revoked_count)


@router.delete("/users/{user_id}/sessions/{session_id}", response_model=auth_schemas.MessageOut)
async def revoke_user_session_admin_route(
    user_id: UUID,
    session_id: UUID,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(auth_deps.get_admin_revoke_user_sessions_use_case),
):
    """Administrador de plataforma: revoca una sesion concreta del usuario (#745)."""
    await use_case.execute(actor_id=str(actor.id), user_id=str(user_id), session_id=str(session_id))
    return auth_schemas.MessageOut(message="Sesion revocada")


@router.get("/users/{user_id}/companies", response_model=list[schemas.CompanyFullWithMembership])
async def read_user_companies_admin(
    user_id: UUID,
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
):
    views = await ListUserCompaniesUseCase(company_repo, member_repo).execute(
        user_id=str(user_id), include_inactive=True
    )
    return [schemas.company_full_with_membership(view) for view in views]


@router.post("/impersonate/{user_id}", response_model=auth_schemas.TokenOut)
async def impersonate_user_admin(
    user_id: UUID,
    response: Response,
    request: Request,
    actor=Depends(deps.require_platform_admin),
    use_case=Depends(auth_deps.get_impersonate_user_use_case),
):
    result = await use_case.execute(
        admin_user_id=str(actor.id),
        admin_email=actor.email,
        target_user_id=str(user_id),
        current_access_token=request.cookies.get("access_token"),
        current_refresh_token=request.cookies.get("refresh_token"),
        existing_admin_refresh_token=request.cookies.get("admin_refresh_token"),
        ip_address=request.client.host if request.client else None,
    )
    if result.backup_access_token and result.backup_refresh_token:
        response.set_cookie(
            key="admin_access_token",
            value=result.backup_access_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=result.backup_access_max_age,
        )
        response.set_cookie(
            key="admin_refresh_token",
            value=result.backup_refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=result.backup_refresh_max_age,
        )
    return apply_auth_cookies(response, result.tokens)
