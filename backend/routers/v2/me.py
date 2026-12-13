"""Perfil propio de la API v2 (`/api/v2/me`): lectura, edicion de nombre y cambio de contrasena."""

import auth
import models
from fastapi import APIRouter, Depends, Request

from routers.v2 import deps as v2_deps
from routers.v2 import user_schemas

router = APIRouter(prefix="/me", tags=["v2-me"])


def _is_impersonated(token: str | None) -> bool:
    """La suplantacion se detecta por el scope del JWT."""
    if not token:
        return False
    try:
        payload = auth.jwt.decode(token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
    except Exception:
        return False
    return payload.get("scope") == "impersonated"


@router.get("", response_model=user_schemas.UserOut)
async def read_me(
    current_user: models.User = Depends(auth.get_verified_user),
    token: str = Depends(auth.get_token_from_request),
    use_case=Depends(v2_deps.get_my_profile_use_case),
):
    is_impersonated = _is_impersonated(token)
    flags = await use_case.execute(user_id=str(current_user.id))
    view_as = getattr(current_user, "view_as", None)
    return user_schemas.user_out(
        current_user,
        is_manager=flags.is_manager,
        is_active_worker=flags.is_active_worker,
        is_impersonated=is_impersonated,
        is_platform_admin=getattr(current_user, "is_platform_admin", False),
        active_company_id=getattr(current_user, "active_company_id", None),
        active_role=getattr(current_user, "active_role", None),
        view_as=view_as,
        is_read_only_view=bool(view_as) or is_impersonated,
    )


@router.put("", response_model=user_schemas.UserOut)
async def update_me(
    body: user_schemas.MyProfileUpdateIn,
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_update_my_profile_use_case),
):
    user = await use_case.execute(user_id=str(current_user.id), changes=body.model_dump(exclude_unset=True))
    return user_schemas.user_out(user)


@router.post("/change-password")
async def change_my_password(
    body: user_schemas.PasswordChangeIn,
    request: Request,
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_change_my_password_use_case),
):
    refresh_token = request.cookies.get("refresh_token")
    keep_refresh_token_hash = auth.hash_refresh_token(refresh_token) if refresh_token else None
    await use_case.execute(
        user_id=str(current_user.id),
        current_password=body.current_password,
        new_password=body.new_password,
        keep_refresh_token_hash=keep_refresh_token_hash,
    )
    return {"message": "Password updated successfully"}


@router.post("/password-setup-email")
async def request_password_setup_email(
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_request_first_password_setup_use_case),
):
    await use_case.execute(user_id=str(current_user.id))
    return {"message": "Password setup email sent"}
