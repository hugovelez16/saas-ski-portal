from datetime import UTC, datetime, timedelta
from uuid import UUID

import access_policy
import audit
import auth
import crud
import models
import schemas
from application.use_cases.company.get_active_membership import GetActiveMembershipUseCase
from database import get_db
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from infrastructure.persistence.sqlalchemy.repositories.company_member_repository import (
    SqlAlchemyCompanyMemberRepository,
)
from sqlalchemy.orm import Session

from routers import deps

router = APIRouter()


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
