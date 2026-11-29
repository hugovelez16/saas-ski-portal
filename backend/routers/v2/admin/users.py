"""Seccion Usuarios y suplantacion de la API v2 de administracion (`/api/v2/admin/users...`).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25): ninguna ruta
interna repite comprobaciones inline de PA.
"""

from uuid import UUID

import schemas as legacy_schemas  # se retira en #199 (solo `Token` de impersonate)
from application.use_cases.company.list_user_companies import ListUserCompaniesUseCase
from database import get_db
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from routers import auth as auth_router
from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import schemas, user_schemas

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


@router.post("/impersonate/{user_id}", response_model=legacy_schemas.Token)
async def impersonate_user_admin(
    user_id: UUID,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    actor=Depends(deps.require_platform_admin),
):
    return auth_router.execute_impersonate_user(
        user_id=user_id, response=response, request=request, db=db, current_user=actor
    )
