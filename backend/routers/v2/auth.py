"""Endpoints de autenticacion, 2FA, sesiones y restablecimiento de contrasena en `/api/v2/auth`."""

from typing import Any

import auth
from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.entities.user import User as DomainUser
from src.access.domain.entities.user import UserRole
from src.shared.domain.domain_exceptions import AuthenticationException, DisposableEmailException
from starlette.background import BackgroundTask

from routers.v2 import auth_deps, auth_schemas
from routers.v2.auth_abuse_errors import disposable_email_error
from routers.v2.auth_cookies import apply_auth_cookies, delete_auth_cookie, delete_session_hint
from routers.v2.base_schemas import rechazar_surrogates_formulario

router = APIRouter(prefix="/auth", tags=["v2-auth"])


def _to_domain_user(current_user: Any) -> DomainUser:
    raw_role = getattr(current_user.role, "value", current_user.role)
    role = UserRole.ADMIN if raw_role == "admin" else UserRole.USER
    return DomainUser(
        id=str(current_user.id),
        email=current_user.email,
        first_name=getattr(current_user, "first_name", "") or "",
        last_name=getattr(current_user, "last_name", "") or "",
        is_active=bool(current_user.is_active),
        role=role,
        must_change_password=bool(getattr(current_user, "must_change_password", False)),
        has_password=bool(getattr(current_user, "has_password", True)),
        is_2fa_enabled=bool(current_user.is_2fa_enabled),
        has_otp_secret=bool(getattr(current_user, "otp_secret", None)),
        email_verified_at=getattr(current_user, "email_verified_at", None),
        google_sub=getattr(current_user, "google_sub", None),
    )


@router.post("/register", status_code=202, response_model=auth_schemas.MessageOut)
async def register(data: auth_schemas.RegisterIn, request: Request, background_tasks: BackgroundTasks, use_case=Depends(auth_deps.get_register_user_use_case)):
    try:
        pending = await use_case.execute(
            email=str(data.email), password=data.password, first_name=data.first_name, last_name=data.last_name
        )
    except DisposableEmailException as exc:
        raise await disposable_email_error(request, exc) from None
    if pending is not None:
        # Las tareas de fondo corren en serie y `execute` ya registro el despacho push del aviso al PA (#469):
        # el correo va al principio para que no espere a los reintentos del push.
        background_tasks.tasks.insert(0, BackgroundTask(use_case.send_verification_email, pending))
    return {"message": auth_schemas.MSG_REGISTER_ACCEPTED}


@router.post("/verify-email", response_model=auth_schemas.MessageOut)
async def verify_email(data: auth_schemas.VerifyEmailIn, use_case=Depends(auth_deps.get_verify_email_use_case)):
    await use_case.execute(token=data.token)
    return {"message": auth_schemas.MSG_EMAIL_VERIFIED}


@router.post("/resend-verification", status_code=202, response_model=auth_schemas.MessageOut)
async def resend_verification(data: auth_schemas.ResendVerificationIn, request: Request, background_tasks: BackgroundTasks, use_case=Depends(auth_deps.get_resend_verification_use_case)):
    try:
        pending = await use_case.execute(email=str(data.email))
    except DisposableEmailException as exc:
        raise await disposable_email_error(request, exc) from None
    if pending is not None:
        background_tasks.add_task(use_case.send_verification_email, pending)
    return {"message": auth_schemas.MSG_RESEND_ACCEPTED}


@router.get("/dev-status", response_model=auth_schemas.DevStatusOut)
async def get_dev_status(use_case=Depends(auth_deps.get_dev_status_use_case)):
    result = use_case.execute()
    return {"dev_bypass": result.dev_bypass, "email": result.email}


@router.post("/dev-login", response_model=auth_schemas.TokenOut)
async def dev_bypass_login(
    response: Response,
    request: Request,
    use_case=Depends(auth_deps.get_dev_login_use_case),
):
    ip = request.client.host if request.client else "127.0.0.1"
    result = await use_case.execute(ip_address=ip)
    return apply_auth_cookies(response, result)


@router.post("/token", response_model=auth_schemas.TokenOut)
async def login_for_access_token(
    response: Response,
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    company_id: str | None = Form(None),
    use_case=Depends(auth_deps.get_login_use_case),
):
    rechazar_surrogates_formulario({"username": form_data.username, "password": form_data.password, "company_id": company_id})
    result = await use_case.execute(
        email=form_data.username,
        password=form_data.password,
        company_id=company_id,
        device_name=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return apply_auth_cookies(response, result)


@router.post("/verify-2fa", response_model=auth_schemas.TokenOut)
async def verify_2fa(
    data: auth_schemas.VerifyTwoFactorIn,
    response: Response,
    request: Request,
    current_user: Any = Depends(auth.get_current_user),
    use_case=Depends(auth_deps.get_verify_two_factor_use_case),
):
    result = await use_case.execute(
        user=_to_domain_user(current_user),
        token_scope=getattr(current_user, "token_scope", None),
        code=data.code,
        pending_token=auth.get_token_from_request(request),
        company_id=str(data.company_id) if data.company_id else None,
        device_name=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return apply_auth_cookies(response, result)


@router.post("/refresh-token", response_model=auth_schemas.RefreshTokenOut)
async def refresh_access_token(
    request: Request,
    response: Response,
    use_case=Depends(auth_deps.get_refresh_session_use_case),
):
    try:
        new_access_token, max_age = await use_case.execute(refresh_token=request.cookies.get("refresh_token"))
    except AuthenticationException as exc:
        # Mismo contrato que domain_exception_handler (main.py): 401 y body {"detail": ...}.
        # Se devuelve aqui para poder borrar la pista de sesion en la misma respuesta.
        headers = {"WWW-Authenticate": exc.www_authenticate} if exc.www_authenticate else None
        failed = JSONResponse(status_code=401, content={"detail": exc.message}, headers=headers)
        # Durante una suplantacion la sesion del PA sigue viva en admin_* (R-ACC-52, #436): se mantiene la pista.
        if "admin_refresh_token" not in request.cookies:
            delete_session_hint(failed)
        return failed
    response.set_cookie(
        key="access_token",
        value=new_access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=max_age,
    )
    return {"access_token": "cookie", "token_type": "bearer"}


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    use_case=Depends(auth_deps.get_logout_use_case),
):
    # Sesion actual y respaldo del PA durante una suplantacion (R-ACC-52, #264).
    # Cada cookie es un kwarg del caso de uso.
    cookies = ("access_token", "refresh_token", "admin_access_token", "admin_refresh_token")
    await use_case.execute(**{name: request.cookies.get(name) for name in cookies})
    for name in cookies:
        delete_auth_cookie(response, name)
    delete_session_hint(response)
    return {"message": "Logged out successfully"}


@router.post("/2fa/setup", response_model=auth_schemas.TwoFactorSetupOut)
async def setup_2fa(
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_setup_two_factor_use_case),
):
    result = await use_case.execute(user=_to_domain_user(current_user))
    return {"secret": result.secret, "qr_code_uri": result.qr_code_uri}


@router.post("/2fa/activate")
async def activate_2fa(
    data: auth_schemas.TwoFactorCodeIn,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_activate_two_factor_use_case),
):
    await use_case.execute(user=_to_domain_user(current_user), code=data.code)
    return {"message": "2FA activated successfully"}


@router.post("/2fa/disable")
async def disable_2fa(
    data: auth_schemas.TwoFactorCodeIn,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_disable_two_factor_use_case),
):
    await use_case.execute(user=_to_domain_user(current_user), code=data.code)
    return {"message": "2FA disabled"}


@router.get("/sessions", response_model=list[auth_schemas.SessionOut])
async def list_sessions(
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_list_sessions_use_case),
):
    sessions = await use_case.execute(user_id=str(current_user.id))
    return [auth_schemas.session_out(s) for s in sessions]


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_revoke_session_use_case),
):
    await use_case.execute(session_id=session_id, user_id=str(current_user.id))
    return {"message": "Session revoked"}


@router.post("/forgot-password")
async def forgot_password(
    data: auth_schemas.ForgotPasswordIn,
    background_tasks: BackgroundTasks,
    use_case=Depends(auth_deps.get_request_password_reset_use_case),
):
    pending = await use_case.execute(email=str(data.email))
    if pending is not None:
        background_tasks.add_task(use_case.send_password_reset_email, pending)
    return {"message": "If the email exists, a reset link has been sent."}


@router.post("/reset-password")
async def reset_password(
    data: auth_schemas.ResetPasswordIn,
    use_case=Depends(auth_deps.get_confirm_password_reset_use_case),
):
    await use_case.execute(token=data.token, new_password=data.new_password)
    return {"message": "Password updated successfully."}


@router.post("/switch-scope", response_model=auth_schemas.TokenOut)
async def switch_scope(
    data: auth_schemas.SwitchScopeIn,
    response: Response,
    request: Request,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(auth_deps.get_switch_scope_use_case),
):
    result = await use_case.execute(
        user=_to_domain_user(current_user),
        company_id=str(data.company_id) if data.company_id is not None else None,
        view_as=data.view_as,
        token_scope=getattr(current_user, "token_scope", None),
        token_exp=getattr(current_user, "token_exp", None),
        admin_user_id=getattr(current_user, "admin_user_id", None),
        old_refresh_token=request.cookies.get("refresh_token"),
        device_name=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return apply_auth_cookies(response, result)


@router.post("/stop-impersonation")
async def stop_impersonation(
    request: Request,
    response: Response,
    _auth: None = Depends(auth_deps.require_stop_impersonation_auth),
    use_case=Depends(auth_deps.get_stop_impersonation_use_case),
):
    result = await use_case.execute(
        access_token=auth.get_token_from_request(request),
        refresh_token=request.cookies.get("refresh_token"),
        admin_access_token=request.cookies.get("admin_access_token"),
        admin_refresh_token=request.cookies.get("admin_refresh_token"),
    )
    if not result.restored:
        delete_auth_cookie(response, "access_token")
        delete_auth_cookie(response, "refresh_token")
        delete_session_hint(response)
        return {"message": result.message}

    apply_auth_cookies(
        response,
        AuthTokensResult(
            access_token=result.access_token,
            refresh_token=result.refresh_token,
            requires_2fa=False,
            access_max_age=result.access_max_age,
            refresh_max_age=result.refresh_max_age,
        ),
    )
    delete_auth_cookie(response, "admin_access_token")
    delete_auth_cookie(response, "admin_refresh_token")
    return {"message": result.message}
