"""
Authentication Module.

This module handles password hashing, token creation/verification, and current user retrieval.
It uses OAuth2 with Password Flow and JWT tokens.
"""

import hashlib
import logging
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import access_policy
import models
import pyotp
from cryptography.fernet import Fernet
from database import get_db
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from jwt_keys import load_jwt_keys
from passlib.context import CryptContext
from redis_config import redis_manager
from sqlalchemy import or_
from sqlalchemy.orm import Session
from src.access.infrastructure.token_data import TokenData
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository

logger = logging.getLogger(__name__)

# Cryptographic Configuration
# RS256 (Asymmetric) is used for signing and verification.
# The private key signs the token; the public key verifies it.
ALGORITHM = "RS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 30
# Sesion deslizante (#777): ventana en la que el refresh anterior sigue sirviendo tras una rotacion
REFRESH_GRACE_SECONDS = 60
# Tope absoluto de la sesion desde created_at, con independencia de la renovacion
SESSION_ABSOLUTE_MAX_DAYS = 90
# Un login revoca las sesiones del mismo dispositivo inactivas mas de estos dias
STALE_DEVICE_SESSION_DAYS = 7
# La limpieza borra sesiones revocadas o caducadas hace mas de estos dias
SESSION_CLEANUP_RETENTION_DAYS = 7

# Load RSA Keys (ficheros, variables de entorno o par efimero si esta permitido)
PRIVATE_KEY, PUBLIC_KEY = load_jwt_keys()


# Encryption key for OTP secrets
_encryption_key_env = os.getenv("ENCRYPTION_KEY")
if not _encryption_key_env:
    ENCRYPTION_KEY = Fernet.generate_key().decode()
else:
    if len(_encryption_key_env) == 64:
        try:
            import base64

            raw_key = bytes.fromhex(_encryption_key_env)
            ENCRYPTION_KEY = base64.urlsafe_b64encode(raw_key).decode()
        except ValueError:
            ENCRYPTION_KEY = _encryption_key_env
    else:
        ENCRYPTION_KEY = _encryption_key_env

try:
    fernet = Fernet(ENCRYPTION_KEY.encode())
except Exception as e:
    print(f"Warning: Invalid ENCRYPTION_KEY ({e}). Generating a new ephemeral Fernet key for local development.")
    ENCRYPTION_KEY = Fernet.generate_key().decode()
    fernet = Fernet(ENCRYPTION_KEY.encode())

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


def get_token_from_request(request: Request):
    """
    Extracts token from HttpOnly cookie (preferred) or Authorization header.
    """
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
    return token


def encrypt_secret(secret: str) -> str:
    return fernet.encrypt(secret.encode()).decode()


def decrypt_secret(encrypted_secret: str) -> str:
    return fernet.decrypt(encrypted_secret.encode()).decode()


def verify_password(plain_password, hashed_password):
    """Verifies a plain:hashed password match."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password):
    """Generates a Bcrypt hash for a password."""
    return pwd_context.hash(password)


def create_access_token(
    data: dict, expires_delta: timedelta | None = None, expires_at: datetime | None = None
):
    """Creates a JWT access token with an expiration time."""
    to_encode = data.copy()
    now = datetime.now(UTC)
    expire = (
        expires_at
        if expires_at is not None
        else now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    )
    # Added jti for revocation support
    to_encode.update({"exp": expire, "iat": now, "type": "access", "jti": secrets.token_hex(16)})
    return jwt.encode(to_encode, PRIVATE_KEY, algorithm=ALGORITHM)


def create_refresh_token(data: dict):
    """Creates a long-lived JWT refresh token."""
    to_encode = data.copy()
    now = datetime.now(UTC)
    expire = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "iat": now, "type": "refresh", "jti": secrets.token_hex(16)})
    return jwt.encode(to_encode, PRIVATE_KEY, algorithm=ALGORITHM)


def create_reset_token(email: str) -> str:
    """Creates a short-lived JWT reset token (valid for 30 minutes)."""
    to_encode = {"sub": email, "type": "reset"}
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=30)
    to_encode.update({"exp": expire, "iat": now, "jti": secrets.token_hex(16)})
    return jwt.encode(to_encode, PRIVATE_KEY, algorithm=ALGORITHM)


def _reset_jti_key(jti: str) -> str:
    return f"revoked_reset_jti:{jti}"


def verify_reset_token(token: str) -> str | None:
    """Verifica el token de reseteo; None si es invalido, ya consumido o Redis no responde (fallo cerrado)."""
    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "reset":
            return None
        jti = payload.get("jti")
        if not jti:
            return None
        try:
            redis_client = redis_manager.client
            if redis_client is None:
                logger.error("Redis no disponible al verificar token de reseteo; se rechaza")
                return None
            if redis_client.get(_reset_jti_key(jti)):
                return None
        except Exception:
            logger.error("Error de Redis al verificar token de reseteo; se rechaza")
            return None
        return payload.get("sub")
    except JWTError:
        return None


def consume_reset_token(token: str) -> bool:
    """Reclamo atomico de un solo uso del token de reseteo; True solo para el primer llamante."""
    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
        jti = payload.get("jti")
        if not jti:
            return False
        redis_client = redis_manager.client
        if redis_client is None:
            logger.error("Redis no disponible al consumir token de reseteo; se rechaza")
            return False
        claimed = redis_client.set(_reset_jti_key(jti), "consumed", nx=True, ex=3600)
        return bool(claimed)
    except JWTError:
        return False
    except Exception:
        logger.error("Error de Redis al consumir token de reseteo; se rechaza")
        return False


def release_reset_token(token: str) -> None:
    """Libera el reclamo de un token de reseteo para permitir reintentarlo; nunca lanza."""
    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return
    jti = payload.get("jti")
    if not jti:
        return
    try:
        redis_client = redis_manager.client
        if redis_client is None:
            logger.error("Redis no disponible al liberar token de reseteo")
            return
        redis_client.delete(_reset_jti_key(jti))
    except Exception:
        logger.error("Error de Redis al liberar token de reseteo")


def _normalize_uuid(value) -> str | None:
    """Devuelve el UUID en forma canonica, o None si el valor es vacio o mal formado."""
    if value is None or value == "":
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def resolve_active_company(
    db: Session,
    user: models.User,
    requested_company_id,
    *,
    force_none: bool = False,
) -> str | None:
    """
    Decide la empresa activa (`cid`) del token.

    - Platform admin: devuelve la empresa pedida (la existencia la valida switch-scope; una empresa
      suspendida se permite). Con `force_none`, o sin empresa pedida, contexto neutro (None).
    - Resto de usuarios: `requested_company_id` es solo una sugerencia del cliente. Se acepta solo si es
      membresia activa de una empresa activa del usuario. Si no, se usa la primera membresia activa de
      empresa activa ordenada por `sort_order` y `joined_at`. Sin ninguna, None.

    No lee `users.default_company_id` (ya no existe).
    """
    requested = _normalize_uuid(requested_company_id)

    if user.role == models.UserRole.admin:
        return None if force_none else requested

    rows = (
        db.query(models.CompanyMember.company_id)
        .join(models.Company, models.Company.id == models.CompanyMember.company_id)
        .filter(
            models.CompanyMember.user_id == user.id,
            models.CompanyMember.is_active == True,  # noqa: E712
            models.Company.is_active == True,  # noqa: E712
        )
        .order_by(models.CompanyMember.sort_order.asc(), models.CompanyMember.joined_at.asc())
        .all()
    )
    active_ids = [str(row.company_id) for row in rows]

    if requested is not None and requested in active_ids:
        return requested
    return active_ids[0] if active_ids else None


def generate_user_tokens(
    db: Session,
    user: models.User,
    company_id: str | None = None,
    scope: str | None = None,
    force_none: bool = False,
    view_as: str | None = None,
):
    """
    Emite access y refresh token con el contexto minimo del usuario.

    El access token solo lleva `sub`, `scope` y, si hay empresa activa, `cid` (ver
    resolve_active_company). El claim `view_as` solo se incluye si el usuario es platform admin,
    hay `cid` y el valor esta en VIEW_AS_ROLES. El rol de la membresia no va en el token: se lee de BD
    en cada peticion (ver _attach_context).
    """
    is_platform_admin = user.role == models.UserRole.admin
    active_cid = resolve_active_company(db, user, company_id, force_none=force_none)

    data = {"sub": str(user.id), "scope": scope or "full"}
    if active_cid is not None:
        data["cid"] = active_cid
        if is_platform_admin and view_as in access_policy.VIEW_AS_ROLES:
            data["view_as"] = view_as

    access_token = create_access_token(data=data)
    refresh_data = {k: v for k, v in data.items() if k in ("sub", "scope", "cid", "view_as")}
    refresh_token = create_refresh_token(data=refresh_data)
    return access_token, refresh_token


def _attach_context(db: Session, user: models.User, token_data: TokenData, view_as_claim, request: Request | None):
    """Fija en el usuario (transitorio) el contexto de la peticion.

    El rol de plataforma sale de BD (el claim `is_admin` se ignora) y el rol activo de la
    membresia, no del claim `role`. `view_as` solo se respeta para un PA con `cid`.
    """
    # Import diferido: routers.deps importa este modulo.
    from routers import deps

    user.is_platform_admin = user.role == models.UserRole.admin
    user.active_company_id = token_data.company_id
    user.token_scope = token_data.scope
    user.admin_user_id = token_data.admin_user_id
    user.token_exp = token_data.exp

    user.view_as = None
    if user.is_platform_admin and token_data.company_id and view_as_claim in access_policy.VIEW_AS_ROLES:
        user.view_as = view_as_claim
    if request is not None:
        try:
            access_policy.assert_view_as_read_only(user.view_as, request.method, request.scope["path"])
            access_policy.assert_impersonation_read_only(
                token_data.scope, request.method, request.scope["path"]
            )
            access_policy.assert_password_change_done(
                user.must_change_password, token_data.scope, request.method, request.scope["path"]
            )
        except access_policy.PolicyError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    if user.is_platform_admin:
        user.active_role = user.view_as
    elif token_data.company_id:
        facts = deps.load_company_facts(db, user, token_data.company_id)
        user.active_role = facts.membership_role if facts.membership_active else None
    else:
        user.active_role = None


async def get_current_user(token: str = Depends(get_token_from_request), db: Session = Depends(get_db)):
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token missing",
            headers={"WWW-Authenticate": "Bearer"},
        )
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        jti: str = payload.get("jti")

        if payload.get("type") != "access":
            raise credentials_exception

        if user_id is None:
            raise credentials_exception

        # SRE Improvement: Check Blacklist in Redis
        if jti and redis_manager.get(f"bl_{jti}"):
            raise credentials_exception

        token_data = TokenData(
            user_id=user_id,
            company_id=payload.get("cid"),
            scope=payload.get("scope", "full"),
            admin_user_id=payload.get("admin_user_id"),
            exp=payload.get("exp"),
        )
        view_as_claim = payload.get("view_as")
    except JWTError:
        raise credentials_exception

    user = SqlAlchemyUserRepository(db).get_orm_by_id(token_data.user_id)
    if user is None:
        raise credentials_exception
    if user.is_active is False:
        raise HTTPException(status_code=401, detail="Cuenta desactivada", headers={"WWW-Authenticate": "Bearer"})

    _attach_context(db, user, token_data, view_as_claim, None)

    return user


async def get_verified_user(
    request: Request, token: str = Depends(get_token_from_request), db: Session = Depends(get_db)
):
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token missing",
            headers={"WWW-Authenticate": "Bearer"},
        )
    """
    Returns user only if token is fully authenticated (not 2fa_pending).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    two_fa_exception = HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="2FA Verification Required",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        jti: str = payload.get("jti")
        scope: str = payload.get("scope", "")

        if payload.get("type") != "access":
            raise credentials_exception

        if user_id is None:
            raise credentials_exception

        # SRE Improvement: Check Blacklist in Redis
        if jti and redis_manager.get(f"bl_{jti}"):
            raise credentials_exception

        if scope == "2fa_pending":
            raise two_fa_exception

        token_data = TokenData(
            user_id=user_id,
            company_id=payload.get("cid"),
            scope=payload.get("scope", "full"),
            admin_user_id=payload.get("admin_user_id"),
            exp=payload.get("exp"),
        )
        view_as_claim = payload.get("view_as")
    except JWTError:
        raise credentials_exception

    user = SqlAlchemyUserRepository(db).get_orm_by_id(token_data.user_id)
    if user is None:
        raise credentials_exception
    if user.is_active is False:
        raise HTTPException(status_code=401, detail="Cuenta desactivada", headers={"WWW-Authenticate": "Bearer"})

    _attach_context(db, user, token_data, view_as_claim, request)

    return user


# --- TOTP 2FA Logic ---


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str, issuer_name: str | None = None) -> str:
    issuer = issuer_name or os.getenv("TOTP_ISSUER_NAME", "Vesotel System")
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    totp = pyotp.totp.TOTP(secret)
    # valid_window=1 tolera un desfase de reloj de un paso (30 s)
    return totp.verify(code, valid_window=1)


TOTP_MAX_FAILURES = 5
TOTP_FAILURE_WINDOW_SECONDS = 600
TOTP_REPLAY_TTL_SECONDS = 90


def _totp_redis():
    """
    Devuelve el cliente Redis para los controles de 2FA.
    Fallo cerrado: si Redis no esta disponible no se permite verificar codigos.
    """
    client = redis_manager.client
    if client is None:
        raise HTTPException(status_code=503, detail="Servicio de verificacion no disponible")
    return client


def verify_totp_with_protection(user: models.User, code: str) -> bool:
    """
    Verifica un codigo TOTP con limite de intentos y proteccion anti-replay.

    Lanza 429 si se superan TOTP_MAX_FAILURES fallos en la ventana y 503 si Redis falla.
    Devuelve True solo si el codigo es valido y no se habia usado antes.
    """
    failures_key = f"2fa_fail_{user.id}"
    try:
        client = _totp_redis()
        failures = client.get(failures_key)
        if failures is not None and int(failures) >= TOTP_MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Demasiados intentos. Intentalo de nuevo en unos minutos")

        secret = decrypt_secret(user.otp_secret)
        if not verify_totp_code(secret, code):
            count = client.incr(failures_key)
            if count == 1:
                client.expire(failures_key, TOTP_FAILURE_WINDOW_SECONDS)
            return False

        # Anti-replay: un mismo codigo solo puede usarse una vez
        if not client.set(f"2fa_used_{user.id}_{code}", "1", nx=True, ex=TOTP_REPLAY_TTL_SECONDS):
            return False

        client.delete(failures_key)
        return True
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Servicio de verificacion no disponible") from exc


# --- Session Management ---


def hash_refresh_token(refresh_token: str) -> str:
    """Devuelve el hash SHA-256 hexadecimal del refresh token."""
    return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()


def _extract_refresh_expires_at(refresh_token: str) -> datetime:
    """Extrae la caducidad UTC del JWT de refresh o usa el TTL por defecto."""
    try:
        claims = jwt.get_unverified_claims(refresh_token)
        exp = claims.get("exp")
        if isinstance(exp, (int, float)) and not isinstance(exp, bool):
            return datetime.fromtimestamp(exp, UTC)
    except JWTError:
        pass
    return datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)


def create_session(
    db: Session,
    user_id: str,
    refresh_token: str,
    device_name: str = None,
    ip_address: str = None,
    expires_at: datetime | None = None,
    *,
    commit: bool = True,
):
    session = models.UserSession(
        user_id=user_id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        expires_at=expires_at or _extract_refresh_expires_at(refresh_token),
        device_name=device_name,
        ip_address=ip_address,
        last_active=datetime.now(UTC),
    )
    db.add(session)
    if commit:
        db.commit()
    else:
        db.flush()
    return session


def live_session_filters(now: datetime) -> tuple:
    """Condiciones de sesion viva: activa, no revocada, no caducada y dentro del tope absoluto."""
    return (
        models.UserSession.is_active == True,  # noqa: E712
        models.UserSession.revoked_at.is_(None),
        or_(models.UserSession.expires_at.is_(None), models.UserSession.expires_at > now),
        models.UserSession.created_at > now - timedelta(days=SESSION_ABSOLUTE_MAX_DAYS),
    )


def grace_session_filters(token_hash: str, now: datetime) -> tuple:
    """Condiciones del refresh anterior a la rotacion, dentro de la ventana de gracia."""
    return (
        models.UserSession.previous_refresh_token_hash == token_hash,
        models.UserSession.rotated_at > now - timedelta(seconds=REFRESH_GRACE_SECONDS),
    )


def get_session_by_token(db: Session, refresh_token: str):
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(refresh_token)
    session = (
        db.query(models.UserSession)
        .filter(models.UserSession.refresh_token_hash == token_hash, *live_session_filters(now))
        .first()
    )
    if session is not None:
        return session
    return db.query(models.UserSession).filter(*grace_session_filters(token_hash, now), *live_session_filters(now)).first()


def revoke_session(db: Session, refresh_token: str, *, commit: bool = True):
    token_hash = hash_refresh_token(refresh_token)
    session = (
        db.query(models.UserSession)
        .filter(
            models.UserSession.refresh_token_hash == token_hash,
            models.UserSession.is_active == True,
        )
        .first()
    )
    if session is None:
        # Sin ventana de tiempo: revocar siempre es el lado seguro (un logout con el token anterior cierra la sesion).
        session = (
            db.query(models.UserSession)
            .filter(
                models.UserSession.previous_refresh_token_hash == token_hash,
                models.UserSession.is_active == True,
            )
            .first()
        )
    if session:
        session.is_active = False
        session.revoked_at = datetime.now(UTC)
        if commit:
            db.commit()
        else:
            db.flush()
    return session


def blacklist_token(token: str):
    """
    Blacklists an access token in Redis until it expires.
    """
    try:
        payload = jwt.decode(token, PUBLIC_KEY, algorithms=[ALGORITHM])
        jti = payload.get("jti")
        exp = payload.get("exp")
        if jti and exp:
            now = datetime.now(UTC).timestamp()
            ttl = int(exp - now)
            if ttl > 0:
                redis_manager.set(f"bl_{jti}", "1", ex=ttl)
    except JWTError:
        pass


# TOTP is now the primary 2FA method. Legacy email-based 2FA logic removed.

# Legacy Device Token logic removed in favor of UserSession
