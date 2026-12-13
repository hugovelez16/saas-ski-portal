"""Acceso con Google en `/api/v2/auth/google` (#202, R-ACC-80). Redirecciones 302 hacia /login o la ruta pedida."""

import secrets
from typing import Optional
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from src.access.application.use_cases.auth.google_sign_in import GoogleSignInRejected, GoogleSignInUseCase
from src.access.domain.ports.oauth_provider_port import GoogleOAuthProviderPort, OAuthProviderError

from routers.v2 import auth_deps
from routers.v2.auth_cookies import apply_auth_cookies

router = APIRouter(prefix="/auth/google", tags=["v2-auth"])

STATE_COOKIE = "google_oauth_state"
NEXT_COOKIE = "google_oauth_next"
FLOW_COOKIE_MAX_AGE = 600
NOT_CONFIGURED_DETAIL = "El acceso con Google no esta configurado en este entorno"
LOGIN_PATH = "/login"
HOME_PATH = "/"


def _set_flow_cookie(response: Response, name: str, value: str) -> None:
    response.set_cookie(
        key=name,
        value=value,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=FLOW_COOKIE_MAX_AGE,
        path="/",
    )


def _clear_flow_cookies(response: Response) -> None:
    for name in (STATE_COOKIE, NEXT_COOKIE):
        response.delete_cookie(key=name, path="/", secure=True, httponly=True, samesite="lax")


def _safe_next(candidate: Optional[str]) -> Optional[str]:
    """Acepta solo rutas relativas del propio sitio; evita open redirect y caracteres de control."""
    if not candidate or not candidate.startswith("/"):
        return None
    if candidate.startswith("//") or "\\" in candidate:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in candidate):
        return None
    return candidate


def _state_matches(state: Optional[str], stored_state: Optional[str]) -> bool:
    if not state or not stored_state:
        return False
    return secrets.compare_digest(state.encode("utf-8"), stored_state.encode("utf-8"))


def _read_next_cookie(request: Request) -> Optional[str]:
    """Lee la ruta `next` guardada en el inicio (codificada en cookie) y la revalida antes de usarla."""
    raw = request.cookies.get(NEXT_COOKIE)
    if not raw:
        return None
    return _safe_next(unquote(raw))


def _redirect_with_cleared_cookies(target: str) -> RedirectResponse:
    response = RedirectResponse(target, status_code=302)
    _clear_flow_cookies(response)
    return response


def _login_error(code: str) -> str:
    return f"{LOGIN_PATH}?google_error={code}"


@router.get("/start")
async def google_start(
    next_path: Optional[str] = Query(default=None, alias="next"),
    provider: GoogleOAuthProviderPort = Depends(auth_deps.get_google_oauth_provider),
):
    if not provider.is_configured():
        raise HTTPException(status_code=503, detail=NOT_CONFIGURED_DETAIL)

    state = secrets.token_urlsafe(32)
    response = RedirectResponse(provider.authorization_url(state=state), status_code=302)
    _set_flow_cookie(response, STATE_COOKIE, state)
    safe_next = _safe_next(next_path)
    if safe_next is not None:
        _set_flow_cookie(response, NEXT_COOKIE, quote(safe_next, safe=""))
    return response


@router.get("/callback")
async def google_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    provider: GoogleOAuthProviderPort = Depends(auth_deps.get_google_oauth_provider),
    use_case: GoogleSignInUseCase = Depends(auth_deps.get_google_sign_in_use_case),
):
    if not provider.is_configured():
        raise HTTPException(status_code=503, detail=NOT_CONFIGURED_DETAIL)

    if error is not None:
        return _redirect_with_cleared_cookies(_login_error("cancelled"))

    if not code or not _state_matches(state, request.cookies.get(STATE_COOKIE)):
        return _redirect_with_cleared_cookies(_login_error("state"))

    try:
        identity = await provider.fetch_identity(code=code)
    except OAuthProviderError:
        return _redirect_with_cleared_cookies(_login_error("provider"))

    try:
        result = await use_case.execute(
            identity=identity,
            device_name=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
        )
    except GoogleSignInRejected as exc:
        return _redirect_with_cleared_cookies(_login_error(exc.reason))

    safe_next = _read_next_cookie(request)
    if result.requires_2fa:
        target = f"{LOGIN_PATH}?google_2fa=1"
        if safe_next is not None:
            target += f"&next={quote(safe_next, safe='')}"
    else:
        target = safe_next or HOME_PATH

    response = RedirectResponse(target, status_code=302)
    apply_auth_cookies(response, result)
    _clear_flow_cookies(response)
    return response


