"""
Main API Application Module.

This module defines the FastAPI application, API endpoints, and middleware configuration.
It serves as the entry point for the backend service.
"""

import asyncio
import itertools
import math
import os
import re
from contextlib import asynccontextmanager

import database
from access_policy import PolicyError
from contracts import MissingWorklogDatesError, MissingWorklogUnitError
from database import LOCK_TIMEOUT_MS, SessionLocal, apply_lock_timeout
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from log_redaction import install_log_redaction, redact_calendar_feed_path
from request_id import REQUEST_ID_HEADER, RequestIdMiddleware, unhandled_exception_handler

# Import modular routers
from routers import v2
from sqlalchemy import or_, text
from sqlalchemy.exc import OperationalError
from src.push.domain.notification_policy import PENDING_LOOP_INTERVAL_SECONDS
from src.push.infrastructure.background_tasks_queue import (
    process_pending_notifications_job,
    push_loop_status,
    record_push_loop_heartbeat,
)
from src.shared.domain.domain_exceptions import (
    AuthenticationException,
    BadRequestException,
    ConflictException,
    DomainException,
    EmailDeliveryException,
    EntityNotFoundException,
    GatewayTimeoutException,
    InactiveMembershipException,
    InvalidRateConfigurationException,
    ModuleAccessDeniedException,
    RateLimitExceededException,
    ServiceUnavailableException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)


def perform_session_cleanup():
    """
    Síncrona: Borra de la base de datos las sesiones revocadas o caducadas hace más de 7 días.
    """
    from datetime import UTC, datetime, timedelta

    import auth
    import models

    db = SessionLocal()
    try:
        limit_date = datetime.now(UTC) - timedelta(days=auth.SESSION_CLEANUP_RETENTION_DAYS)
        deleted_count = (
            db.query(models.UserSession)
            .filter(
                or_(
                    models.UserSession.revoked_at < limit_date,
                    models.UserSession.expires_at < limit_date,
                )
            )
            .delete(synchronize_session=False)
        )
        db.commit()
        print(f"Session Cleanup: Borradas {deleted_count} sesiones revocadas o caducadas.")
    except Exception as e:
        print(f"Session Cleanup Error: {e}")
        db.rollback()
    finally:
        db.close()


async def cleanup_expired_sessions_loop():
    """
    Bucle en segundo plano para limpiar sesiones cada 24 horas.
    """
    while True:
        try:
            print("Iniciando tarea periódica de limpieza de sesiones...")
            await asyncio.to_thread(perform_session_cleanup)
        except Exception as e:
            print(f"Error en bucle de limpieza de sesiones: {e}")
        # Esperar 24 horas
        await asyncio.sleep(86400)


async def push_notifications_loop():
    """
    Bucle en segundo plano (issue #99): genera recordatorios de turno y despacha avisos aplazados cada minuto.
    """
    while True:
        try:
            await process_pending_notifications_job()
            record_push_loop_heartbeat()
        except Exception as e:
            print(f"Error en bucle de avisos push: {e}")
        await asyncio.sleep(PENDING_LOOP_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for FastAPI.
    Handles startup logic (waiting for DB) and shutdown logic.
    """
    # Verify encryption key presence before startup
    if not os.getenv("ENCRYPTION_KEY"):
        print("CRITICAL ERROR: ENCRYPTION_KEY environment variable is not set!")
        raise RuntimeError("ENCRYPTION_KEY environment variable is not set. Aborting startup.")

    # Aborta el arranque si DEV_LOGIN_BYPASS esta activo fuera de ENVIRONMENT=development
    import dev_seed

    dev_seed.assert_dev_bypass_safe()

    # Database readiness check (Wait for DB)
    # Total timeout: 60 seconds (30 retries * 2 seconds)
    retries = 30
    print("Checking database connection...")
    while retries > 0:
        try:
            db = SessionLocal()
            # Simple query to validate connection
            db.execute(text("SELECT 1"))
            print("Database connection established successfully.")

            # Inicializar usuario y empresa de desarrollo si aplica
            if dev_seed.is_dev_mode():
                try:
                    dev_seed.ensure_dev_admin_user(db)
                except Exception as seed_err:
                    print(f"[DevSeed] Error inicializando datos de desarrollo: {seed_err}")

            db.close()
            break
        except OperationalError:
            retries -= 1
            if retries == 0:
                print("Could not connect to database after 60 seconds. Exiting.")
                # The app will likely fail to start properly, but we've tried our best.
                break
            print(f"Database not ready yet. Retrying in 2 seconds... ({retries} attempts remaining)")
            await asyncio.sleep(2)

    # Iniciar la tarea periódica de limpieza de sesiones en segundo plano
    cleanup_task = asyncio.create_task(cleanup_expired_sessions_loop())
    # Iniciar el bucle de avisos push (recordatorios y aplazados, issue #99)
    # En ENVIRONMENT=test no se arranca: sus consultas concurrentes con el DDL de los tests de migracion
    # sobre PostgreSQL provocan deadlocks. El caso de uso y el job se prueban directamente.
    push_task = None if os.getenv("ENVIRONMENT") == "test" else asyncio.create_task(push_notifications_loop())

    yield

    # Cancelar la tarea de limpieza de sesiones al apagar la aplicación
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        print("Tarea periódica de limpieza de sesiones cancelada.")
    # Cancelar el bucle de avisos push al apagar la aplicación
    if push_task is not None:
        push_task.cancel()
        try:
            await push_task
        except asyncio.CancelledError:
            print("Bucle de avisos push cancelado.")
    # Shutdown logic can be added here if needed (e.g. closing Redis connections)


app = FastAPI(
    title="Vesotel Gestor Jornada API",
    description="API for managing work logs and user settings.",
    root_path="/api",
    lifespan=lifespan,
)
install_log_redaction()
# Limite de espera de bloqueos solo para la aplicacion (#664); scripts y migraciones usan el mismo motor sin limite.
apply_lock_timeout(database.engine)


@app.exception_handler(PolicyError)
async def policy_error_handler(request: Request, exc: PolicyError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


DOMAIN_EXCEPTION_STATUS = (
    (EntityNotFoundException, 404),
    (ConflictException, 409),
    (ValidationDomainException, 422),
    (UnauthorizedDomainActionException, 403),
    (InactiveMembershipException, 403),
    (ModuleAccessDeniedException, 403),
    (InvalidRateConfigurationException, 422),
    (AuthenticationException, 401),
    (RateLimitExceededException, 429),
    (ServiceUnavailableException, 503),
    (GatewayTimeoutException, 504),
    (BadRequestException, 400),
    (EmailDeliveryException, 500),
)


@app.exception_handler(DomainException)
async def domain_exception_handler(request: Request, exc: DomainException):
    """Traduce las excepciones de dominio (v2) a HTTP; una DomainException sin mapear sale como 400."""
    status_code = next((code for cls, code in DOMAIN_EXCEPTION_STATUS if isinstance(exc, cls)), 400)
    headers: dict[str, str] = {}
    if isinstance(exc, AuthenticationException) and exc.www_authenticate:
        headers["WWW-Authenticate"] = exc.www_authenticate
    if isinstance(exc, RateLimitExceededException) and exc.retry_after is not None:
        headers["Retry-After"] = str(exc.retry_after)
    content = {"detail": exc.message}
    payload = getattr(exc, "payload", None)
    if isinstance(payload, dict) and payload:
        content["plan_limit"] = payload
    if status_code >= 500:
        request_id = getattr(request.state, "request_id", None)
        content["request_id"] = request_id
        headers[REQUEST_ID_HEADER] = request_id
    return JSONResponse(status_code=status_code, content=content, headers=headers or None)


@app.exception_handler(OperationalError)
async def operational_error_handler(request: Request, exc: OperationalError):
    """Un bloqueo que supera lock_timeout (55P03) responde 503 con Retry-After; el resto sigue en 500 (#664)."""
    if getattr(exc.orig, "pgcode", None) != "55P03":
        raise exc
    request_id = getattr(request.state, "request_id", None)
    print(f"[WARNING] Bloqueo no liberado a tiempo (55P03): request_id={request_id}")
    return JSONResponse(
        status_code=503,
        content={"detail": "El recurso esta ocupado, intentalo de nuevo en unos segundos", "request_id": request_id},
        headers={"Retry-After": str(LOCK_TIMEOUT_MS // 1000), REQUEST_ID_HEADER: request_id},
    )


@app.exception_handler(MissingWorklogUnitError)
async def missing_worklog_unit_error_handler(request: Request, exc: MissingWorklogUnitError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(MissingWorklogDatesError)
async def missing_worklog_dates_error_handler(request: Request, exc: MissingWorklogDatesError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _make_json_safe(value):
    """
    Prepara el contenido para JSONResponse: sustituye NaN e infinitos por texto (JSONResponse no admite
    floats no finitos) y cada surrogate suelto (U+D800-U+DFFF) por U+FFFD, tanto en cadenas como en claves de dict.
    """
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, str):
        return re.sub(r"[\ud800-\udfff]", "\ufffd", value)
    if isinstance(value, dict):
        return {_make_json_safe(key): _make_json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_make_json_safe(item) for item in value]
    return value


def _encode_bytes(value: bytes) -> str:
    # Un cuerpo no UTF-8 no se devuelve crudo: solo su longitud.
    try:
        return value.decode()
    except UnicodeDecodeError:
        return f"<{len(value)} bytes>"


MAX_422_ERRORS = 50
MAX_422_VALUE_CHARS = 1024
MAX_422_VALUE_DEPTH = 20
MAX_422_TEXT_CHARS = 500
MAX_422_LOC_ITEMS = 20
_FIN_ITERACION = object()


def _iterador_de_nodos(valor):
    # Hijos de un contenedor: claves y valores de un dict, elementos del resto.
    if isinstance(valor, dict):
        return itertools.chain.from_iterable(valor.items())
    return iter(valor)


def _cabe_en_json(valor) -> bool:
    """
    Indica si `valor` cabe en un presupuesto aproximado de MAX_422_VALUE_CHARS caracteres (sin contar escapes
    del JSON) y anida como mucho MAX_422_VALUE_DEPTH niveles. Corta en cuanto se agota, para no codificar ni
    copiar un valor grande.
    """
    restante = MAX_422_VALUE_CHARS
    pila = [iter((valor,))]
    while pila:
        nodo = next(pila[-1], _FIN_ITERACION)
        if nodo is _FIN_ITERACION:
            pila.pop()
            continue
        restante -= 1
        if isinstance(nodo, (str, bytes)):
            restante -= len(nodo)
        elif isinstance(nodo, (dict, list, tuple, set)):
            if len(pila) > MAX_422_VALUE_DEPTH:
                return False
            restante -= 2
            pila.append(_iterador_de_nodos(nodo))
        else:
            restante -= len(str(nodo))
        if restante < 0:
            return False
    return True


def _recorta_error(error: dict) -> dict:
    # `input` y `ctx` se omiten si son demasiado grandes o profundos; `msg` y `loc` se truncan.
    recortado = {}
    for clave, valor in error.items():
        if clave in ("input", "ctx") and not _cabe_en_json(valor):
            continue
        if clave == "msg" and isinstance(valor, str):
            valor = valor[:MAX_422_TEXT_CHARS]
        elif clave == "loc" and isinstance(valor, (list, tuple)):
            valor = [
                item[:MAX_422_TEXT_CHARS] if isinstance(item, str) else item for item in valor[:MAX_422_LOC_ITEMS]
            ]
        recortado[clave] = valor
    return recortado


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(request: Request, exc: RequestValidationError):
    # Cada error incluye el valor de entrada (`input`), que puede ser NaN, surrogates sueltos (p. ej. un \ud83d
    # sin par) o bytes (cuerpo sin decodificar): se sanea para serializar el 422 sin errores Unicode.
    errores = [_recorta_error(error) for error in exc.errors()[:MAX_422_ERRORS]]
    content = _make_json_safe(jsonable_encoder(errores, custom_encoder={bytes: _encode_bytes}))
    return JSONResponse(status_code=422, content={"detail": content})


@app.get("/health", tags=["system"])
def health_check():
    """Endpoint de comprobacion de salud para Docker Compose y Gateway Nginx."""
    return {"status": "ok", "version": os.getenv("APP_VERSION", "dev"), "push_loop": push_loop_status()}


app.add_exception_handler(Exception, unhandled_exception_handler)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    origin = request.headers.get("origin")
    request_id = getattr(request.state, "request_id", None)
    ruta = redact_calendar_feed_path(request.url.path)
    print(f"Incoming Request: {request.method} {ruta} | Origin: {origin} | request_id={request_id}")
    try:
        return await call_next(request)
    except Exception as e:
        print(f"Request Failed: request_id={request_id} | {e}")
        raise e


# CORS Configuration
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
origins = [origin.strip() for origin in allowed_origins_env.split(",")] if allowed_origins_env else []

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", REQUEST_ID_HEADER],
)
# Se registra despues de CORS: queda como el middleware mas externo (issue #59).
app.add_middleware(RequestIdMiddleware)

# Include routers
app.include_router(v2.router)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
