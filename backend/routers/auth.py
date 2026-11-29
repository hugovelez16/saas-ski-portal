import logging
import os
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

import access_policy
import audit
import auth
import crud
import dev_seed
import models
import schemas
from application.use_cases.company.get_active_membership import GetActiveMembershipUseCase
from database import get_db
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from infrastructure.persistence.sqlalchemy.repositories.company_member_repository import (
    SqlAlchemyCompanyMemberRepository,
)
from sqlalchemy.orm import Session

from routers import deps

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/auth/dev-status")
async def get_dev_status():
    """
    Retorna si el bypass de desarrollo esta activo y el correo configurado.
    """
    dev_mode = dev_seed.is_dev_mode()
    return {
        "dev_bypass": dev_mode,
        "email": os.getenv("DEV_ADMIN_EMAIL", "admin@vesotel.com") if dev_mode else None
    }

@router.post("/auth/dev-login", response_model=schemas.Token)
async def dev_bypass_login(
    response: Response,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Bypass de desarrollo: Inicia sesion directamente como el usuario administrador
    configurado en las variables de entorno sin requerir contrasena.
    Solo disponible si el entorno es de desarrollo.
    """
    if not dev_seed.is_dev_mode():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dev bypass is only available in development environment."
        )

    user = dev_seed.ensure_dev_admin_user(db)
    access_token, refresh_token = auth.generate_user_tokens(db, user)

    # Crear sesion en base de datos
    auth.create_session(
        db,
        user_id=str(user.id),
        refresh_token=refresh_token,
        device_name="Dev Bypass Auto-Login",
        ip_address=request.client.host if request.client else "127.0.0.1"
    )

    # Establecer cookies HttpOnly
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    )

    return {
        "access_token": "cookie",
        "token_type": "bearer",
        "requires_2fa": False
    }

@router.post("/token", response_model=schemas.Token)
async def login_for_access_token(
    response: Response,
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    company_id: str | None = Form(None),
    db: Session = Depends(get_db),
):
    """
    Step 1: Validate email/password.
    If 2FA is enabled, return provisional token (sin cid; el cliente reenvia companyId en verify-2fa).
    Otherwise, create session and return full tokens.
    `company_id` (campo de formulario opcional) es solo una sugerencia: el servidor solo lo acepta si es
    membresia activa de empresa activa; si no, aplica el fallback por sort_order. Un PA siempre entra en
    contexto neutro.
    """
    dev_email = os.getenv("DEV_ADMIN_EMAIL", "admin@vesotel.com").strip().lower()
    is_dev = dev_seed.is_dev_mode()

    user = crud.get_user_by_email(db, form_data.username)

    # En desarrollo, si es el usuario dev y no existe o las credenciales no coinciden, permitir acceso directo
    if is_dev and (not user or form_data.username.lower() == dev_email):
        user = dev_seed.ensure_dev_admin_user(db)
    elif not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Cuenta desactivada: se comprueba tras validar la contrasena (en desarrollo ensure_dev_admin_user la reactiva)
    if user.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada. Contacta con el administrador",
        )

    # Check if 2FA is required
    if user.is_2fa_enabled:
        # Issue provisional token (short lived, specific scope)
        provisional_token = auth.create_access_token(
            data={"sub": str(user.id), "scope": "2fa_pending"}, expires_delta=timedelta(minutes=5)
        )
        # Set provisional access token as cookie
        response.set_cookie(
            key="access_token",
            value=provisional_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=300,  # 5 mins
        )
        return {
            "access_token": "cookie",  # Signal that it's in a cookie
            "token_type": "bearer",
            "requires_2fa": True,
        }

    # No 2FA: Create full session with company context (PA: neutro)
    access_token, refresh_token = auth.generate_user_tokens(
        db,
        user,
        company_id=company_id,
        force_none=user.role == models.UserRole.admin,
    )

    # Store session in DB
    auth.create_session(
        db,
        user_id=str(user.id),
        refresh_token=refresh_token,
        device_name=request.headers.get("user-agent"),
        ip_address=request.client.host,
    )

    # Set HttpOnly Cookies for both tokens
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}


@router.post("/verify-2fa", response_model=schemas.Token)
async def verify_2fa(
    data: schemas.Verify2FA,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """
    Verify TOTP code and issue final tokens.
    `companyId` (opcional) sigue la misma regla que el login: sugerencia validada en servidor.
    """
    # Solo el token provisional emitido tras validar la contrasena puede completar el 2FA
    if getattr(current_user, "token_scope", None) != "2fa_pending":
        raise HTTPException(status_code=403, detail="Se requiere un token de verificacion 2FA")

    if not current_user.is_2fa_enabled or not current_user.otp_secret:
        raise HTTPException(status_code=400, detail="2FA not enabled for this user")

    if not auth.verify_totp_with_protection(current_user, data.code):
        raise HTTPException(status_code=400, detail="Invalid verification code")

    # El token provisional queda invalidado: no se puede reutilizar
    pending_token = auth.get_token_from_request(request)
    if pending_token:
        try:
            pending_payload = auth.jwt.decode(pending_token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
            pending_jti = pending_payload.get("jti")
            if pending_jti:
                ttl = max(int(pending_payload.get("exp", 0) - time.time()), 1)
                auth.redis_manager.set(f"bl_{pending_jti}", "1", ex=ttl)
        except auth.JWTError:
            pass

    # Issue Full Tokens with company context (PA: neutro)
    access_token, refresh_token = auth.generate_user_tokens(
        db,
        current_user,
        company_id=str(data.company_id) if data.company_id else None,
        force_none=bool(getattr(current_user, "is_platform_admin", False)),
    )

    # Create Session
    auth.create_session(
        db,
        user_id=str(current_user.id),
        refresh_token=refresh_token,
        device_name=request.headers.get("user-agent"),
        ip_address=request.client.host,
    )

    # Cookies
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}


@router.post("/refresh-token")
async def refresh_access_token(request: Request, response: Response, db: Session = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")

    session = auth.get_session_by_token(db, refresh_token)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or revoked session")

    # Verify JWT integrity & expiry
    try:
        payload = auth.jwt.decode(refresh_token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
        if payload.get("type") != "refresh":
            raise auth.JWTError()
        user_id = payload.get("sub")
    except auth.JWTError:
        auth.revoke_session(db, refresh_token)
        raise HTTPException(status_code=401, detail="Token expired or corrupted")

    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if user.is_active is False:
        auth.revoke_session(db, refresh_token)
        raise HTTPException(status_code=401, detail="Cuenta desactivada")

    if payload.get("scope") == "impersonated":
        auth.revoke_session(db, refresh_token)
        raise HTTPException(status_code=401, detail="Una sesion impersonada no se puede renovar")

    raw_cid = payload.get("cid")
    raw_view_as = payload.get("view_as")
    if user.role == models.UserRole.admin and raw_cid and not crud.get_company(db, raw_cid):
        raw_cid = None
        raw_view_as = None

    new_access_token, _ = auth.generate_user_tokens(
        db,
        user,
        company_id=raw_cid,
        scope=payload.get("scope"),
        view_as=raw_view_as,
    )

    # Set as cookie
    response.set_cookie(
        key="access_token",
        value=new_access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )

    return {"access_token": "cookie", "token_type": "bearer"}


@router.post("/logout")
async def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    # 1. Get tokens from cookies
    access_token = request.cookies.get("access_token")
    refresh_token = request.cookies.get("refresh_token")

    # 2. Blacklist Access Token (if exists)
    if access_token:
        auth.blacklist_token(access_token)

    # 3. Revoke Session in DB (if exists)
    if refresh_token:
        auth.revoke_session(db, refresh_token)

    # 4. Clear Cookies
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    response.delete_cookie("admin_access_token")  # Also clear backups if any
    response.delete_cookie("admin_refresh_token")

    return {"message": "Logged out successfully"}


async def _validate_member_switch(
    db: Session, current_user: models.User, data: schemas.SwitchScopeRequest
) -> models.Company:
    if data.view_as is not None:
        raise HTTPException(
            status_code=403,
            detail="Solo el administrador de la plataforma puede usar 'ver como'",
        )
    if data.company_id is None:
        raise HTTPException(status_code=400, detail="company_id is required")

    company = crud.get_company(db, str(data.company_id))
    membership = await GetActiveMembershipUseCase(SqlAlchemyCompanyMemberRepository(db)).execute(
        user_id=str(current_user.id), company_id=str(data.company_id)
    )
    # Anti-enumeracion: inexistente, ajena o sin membresia activa responden igual (P-5)
    if company is None or membership is None:
        raise HTTPException(status_code=403, detail=access_policy.MSG_NO_ACCESS)
    if not company.is_active:
        raise HTTPException(status_code=403, detail=access_policy.MSG_SUSPENDED)
    return company


@router.post("/auth/switch-scope", response_model=schemas.Token)
async def switch_scope(
    data: schemas.SwitchScopeRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """
    SaaS: Switch active company (y modo "ver como" del PA). Emite NUEVOS tokens en cookies.

    El rol del usuario en la empresa sale de la membresia (BD); el cliente no puede enviarlo.
    - Suplantacion (`scope=impersonated`): permite cambiar entre las empresas activas del usuario
      suplantado manteniendo solo lectura (`scope="impersonated"`) y la caducidad restante de los
      10 minutos originales (R-ACC-42).
    - PA: sin company_id -> contexto neutro; con company_id -> esa empresa (suspendida permitida);
      empresa inexistente -> 404; view_as requiere company_id (422).
    - Resto: view_as -> 403; company_id obligatorio (400); sin membresia activa o empresa inexistente
      -> 403 sin detalle; empresa suspendida -> 403.
    """
    token_scope = getattr(current_user, "token_scope", None)
    access_cookie_max_age = auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    if token_scope == "impersonated":
        await _validate_member_switch(db, current_user, data)
        original_exp = getattr(current_user, "token_exp", None)
        admin_user_id = getattr(current_user, "admin_user_id", None)
        if original_exp is None or not admin_user_id:
            raise HTTPException(status_code=401, detail="Could not validate credentials")

        remaining_seconds = max(int(original_exp - datetime.now(UTC).timestamp()), 1)
        access_cookie_max_age = remaining_seconds
        access_token = auth.create_access_token(
            data={
                "sub": str(current_user.id),
                "cid": str(data.company_id),
                "scope": "impersonated",
                "admin_user_id": str(admin_user_id),
            },
            expires_at=datetime.fromtimestamp(original_exp, UTC),
        )
        refresh_token = auth.create_refresh_token(
            data={
                "sub": str(current_user.id),
                "cid": str(data.company_id),
                "scope": "impersonated",
                "admin_user_id": str(admin_user_id),
            }
        )
    elif current_user.role == models.UserRole.admin:
        if data.company_id is None:
            if data.view_as is not None:
                raise HTTPException(status_code=422, detail="view_as requires company_id")
            # Contexto neutro de PA (sin empresa)
            access_token, refresh_token = auth.generate_user_tokens(
                db,
                current_user,
                force_none=True,
                scope=token_scope,
            )
        else:
            if crud.get_company(db, str(data.company_id)) is None:
                raise HTTPException(status_code=404, detail="Empresa no encontrada")
            access_token, refresh_token = auth.generate_user_tokens(
                db,
                current_user,
                company_id=str(data.company_id),
                scope=token_scope,
                view_as=data.view_as,
            )
    else:
        await _validate_member_switch(db, current_user, data)
        access_token, refresh_token = auth.generate_user_tokens(
            db,
            current_user,
            company_id=str(data.company_id),
            scope=token_scope,
        )

    # El refresh nuevo debe quedar registrado como sesion para poder renovarse despues
    old_refresh = request.cookies.get("refresh_token")
    old_session = auth.get_session_by_token(db, old_refresh) if old_refresh else None
    if old_session is not None and old_session.user_id != current_user.id:
        old_session = None
    if old_session is not None:
        auth.revoke_session(db, old_refresh)
    auth.create_session(
        db,
        user_id=str(current_user.id),
        refresh_token=refresh_token,
        device_name=(old_session.device_name if old_session else request.headers.get("user-agent")),
        ip_address=request.client.host if request.client else None,
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=access_cookie_max_age,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}


def _extract_impersonation_ids(request: Request) -> tuple[UUID, UUID] | None:
    """Extrae (admin_user_id, target_user_id) de un token de suplantacion firmado por el servidor."""
    candidates = [
        auth.get_token_from_request(request),
        request.cookies.get("refresh_token"),
    ]
    for token in candidates:
        if not token:
            continue
        try:
            payload = auth.jwt.decode(
                token,
                auth.PUBLIC_KEY,
                algorithms=[auth.ALGORITHM],
                options={"verify_exp": False},
            )
        except auth.JWTError:
            continue
        if payload.get("scope") != "impersonated":
            continue
        admin_raw = payload.get("admin_user_id")
        target_raw = payload.get("sub")
        if not admin_raw or not target_raw:
            continue
        try:
            return UUID(str(admin_raw)), UUID(str(target_raw))
        except (ValueError, TypeError):
            continue
    return None


@router.post("/admin/stop-impersonation")
async def stop_impersonation(request: Request, response: Response, db: Session = Depends(get_db)):
    """
    SRE: Restore Admin session from backup cookies.
    """
    impersonation_ids = _extract_impersonation_ids(request)
    if impersonation_ids is not None:
        admin_uuid, target_uuid = impersonation_ids
        actor_uuid = admin_uuid if db.get(models.User, admin_uuid) is not None else None
        audit.record_audit(
            db,
            action=audit.AuditAction.IMPERSONATION_ENDED,
            actor_id=actor_uuid,
            target_user_id=target_uuid,
        )
        db.commit()

    admin_access = request.cookies.get("admin_access_token")
    admin_refresh = request.cookies.get("admin_refresh_token")

    if not admin_access or not admin_refresh:
        # If no backup, just logout
        response.delete_cookie("access_token")
        response.delete_cookie("refresh_token")
        return {"message": "Impersonation ended (no backup found)"}

    # Restore main cookies from backups
    response.set_cookie(
        key="access_token",
        value=admin_access,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=admin_refresh,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    # Clear backups
    response.delete_cookie("admin_access_token")
    response.delete_cookie("admin_refresh_token")

    return {"message": "Returned to admin session"}


def execute_impersonate_user(
    *,
    user_id: UUID,
    response: Response,
    request: Request,
    db: Session,
    current_user: models.User,
):
    """Inicia sesion suplantada de solo lectura para el usuario objetivo (10 minutos)."""
    target_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="Target user not found")

    # Backup current admin session before impersonating
    current_access = request.cookies.get("access_token")
    current_refresh = request.cookies.get("refresh_token")

    # Generate Hardened Tokens for the target user
    access_token, _ = auth.generate_user_tokens(db, target_user)

    # Re-decode to update scope and exp
    payload = auth.jwt.decode(access_token, auth.PRIVATE_KEY, algorithms=[auth.ALGORITHM])
    payload.update(
        {
            "scope": "impersonated",
            "admin_user_id": str(current_user.id),
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        }
    )
    access_token = auth.jwt.encode(payload, auth.PRIVATE_KEY, algorithm=auth.ALGORITHM)
    refresh_token = auth.create_refresh_token(
        data={"sub": str(target_user.id), "scope": "impersonated", "admin_user_id": str(current_user.id)}
    )

    # Set Backup Cookies ONLY if we are starting a primary impersonation (not nested)
    if current_access and current_refresh and not request.cookies.get("admin_refresh_token"):
        response.set_cookie(
            key="admin_access_token",
            value=current_access,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        response.set_cookie(
            key="admin_refresh_token",
            value=current_refresh,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        )

    audit.record_audit(
        db,
        action=audit.AuditAction.IMPERSONATION_STARTED,
        actor_id=current_user.id,
        target_user_id=target_user.id,
        extra={"target_email": target_user.email},
    )

    # Create Session for the target user (create_session hace commit de la transaccion)
    auth.create_session(
        db,
        user_id=str(target_user.id),
        refresh_token=refresh_token,
        device_name=f"IMPERSONATED by Admin ({current_user.email})",
        ip_address=request.client.host if request.client else None,
    )

    # Set Cookies
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=600,  # 10 mins
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}


@router.post("/admin/impersonate/{user_id}", response_model=schemas.Token)
async def impersonate_user(
    user_id: UUID,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(deps.require_platform_admin),
):
    """
    Impersonation: Global admin can log in as any user.
    """
    return execute_impersonate_user(
        user_id=user_id,
        response=response,
        request=request,
        db=db,
        current_user=current_user,
    )


@router.post("/2fa/setup", response_model=schemas.TOTPSetupResponse)
async def setup_2fa(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_verified_user)):
    """Generates a new TOTP secret for the user (not active yet)."""
    if current_user.is_2fa_enabled:
        raise HTTPException(status_code=409, detail="El 2FA ya esta activo. Desactivalo antes de configurarlo de nuevo")

    secret = auth.generate_totp_secret()
    current_user.otp_secret = auth.encrypt_secret(secret)
    current_user.is_2fa_enabled = False  # Not enabled until verified
    db.commit()

    uri = auth.get_totp_uri(secret, current_user.email)
    return {"secret": secret, "qr_code_uri": uri}


@router.post("/2fa/activate")
async def activate_2fa(
    data: schemas.TOTPActivate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """Verifies the first code and enables 2FA."""
    if not current_user.otp_secret:
        raise HTTPException(status_code=400, detail="2FA setup not initiated")

    if not auth.verify_totp_with_protection(current_user, data.code):
        raise HTTPException(status_code=400, detail="Invalid verification code")

    current_user.is_2fa_enabled = True
    db.commit()
    return {"message": "2FA activated successfully"}


@router.post("/2fa/disable")
async def disable_2fa(
    data: schemas.TOTPDisable,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
):
    """Disables 2FA. Requires a valid TOTP code."""
    if not current_user.is_2fa_enabled or not current_user.otp_secret:
        raise HTTPException(status_code=400, detail="2FA not enabled for this user")

    if not auth.verify_totp_with_protection(current_user, data.code):
        raise HTTPException(status_code=400, detail="Invalid verification code")

    current_user.is_2fa_enabled = False
    current_user.otp_secret = None
    db.commit()
    return {"message": "2FA disabled"}


@router.get("/sessions", response_model=list[schemas.SessionResponse])
async def list_sessions(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_verified_user)):
    """Lists all active sessions for the user."""
    now = datetime.now(UTC)
    return [
        s
        for s in current_user.sessions
        if s.is_active
        and s.revoked_at is None
        and (s.expires_at is None or (s.expires_at.replace(tzinfo=UTC) if s.expires_at.tzinfo is None else s.expires_at) > now)
    ]


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_verified_user)
):
    """Revokes a specific session."""
    session = (
        db.query(models.UserSession)
        .filter(models.UserSession.id == session_id, models.UserSession.user_id == current_user.id)
        .first()
    )

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.is_active = False
    session.revoked_at = datetime.now(UTC)
    db.commit()
    return {"message": "Session revoked"}


@router.post("/auth/forgot-password")
async def forgot_password(data: schemas.PasswordResetRequest, db: Session = Depends(get_db)):
    import email_utils

    user = crud.get_user_by_email(db, data.email)
    if not user:
        # Avoid user enumeration by returning 200 anyway
        return {"message": "If the email exists, a reset link has been sent."}

    # Generate token
    token = auth.create_reset_token(user.email)

    # Send email
    try:
        await email_utils.send_password_reset_email(user.email, token)
    except Exception:
        logger.warning("Error sending password reset email to user %s", user.id)
        raise HTTPException(status_code=500, detail="Failed to send password reset email.")

    return {"message": "If the email exists, a reset link has been sent."}


@router.post("/auth/reset-password")
async def reset_password(data: schemas.PasswordResetConfirm, db: Session = Depends(get_db)):
    email = auth.verify_reset_token(data.token)
    if not email:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")

    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    # Update password and disable must_change_password
    user.hashed_password = auth.get_password_hash(data.new_password)
    user.must_change_password = False
    # Invalidate reset token to prevent replay attacks
    auth.consume_reset_token(data.token)

    return {"message": "Password updated successfully."}
