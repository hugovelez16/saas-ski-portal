"""Correlacion de peticiones con la cabecera X-Request-ID (issue #59).

Middleware ASGI puro (no BaseHTTPMiddleware). Un id entrante valido se conserva; si falta o no es valido
se genera un uuid4. El id queda en `scope["state"]["request_id"]` (para `request.state`) y en un
ContextVar (`get_request_id()`), y se devuelve en la cabecera de toda respuesta.
"""

import logging
import re
import uuid
from contextvars import ContextVar

from fastapi import Request
from fastapi.responses import JSONResponse
from log_redaction import redact_calendar_feed_path
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger(__name__)


def get_request_id() -> str | None:
    return _request_id_var.get()


def _resolve_incoming(scope: Scope) -> str:
    for name, value in scope.get("headers", []):
        if name == b"x-request-id":
            candidate = value.decode("latin-1")
            if _VALID_ID.fullmatch(candidate):
                return candidate
            break
    return str(uuid.uuid4())


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_incoming(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        token = _request_id_var.set(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            _request_id_var.reset(token)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Respuesta 500 generica. Corre fuera del middleware, por eso añade la cabecera a mano."""
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    ruta = redact_calendar_feed_path(request.url.path)
    logger.error("Error no controlado request_id=%s %s %s", request_id, request.method, ruta, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error", "request_id": request_id},
        headers={REQUEST_ID_HEADER: request_id},
    )
