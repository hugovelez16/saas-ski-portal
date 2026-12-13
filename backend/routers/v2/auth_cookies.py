"""Cookies de autenticacion y pista de sesion de `/api/v2/auth`."""

from typing import Any

from fastapi import Response
from src.access.application.use_cases.auth.models import AuthTokensResult

# Pista booleana no sensible para que el proxy de Next redirija `/` sin pintar la landing.
# No lleva datos del usuario ni autoriza nada (#436).
SESSION_HINT_COOKIE = "session_hint"


def delete_session_hint(response: Response) -> None:
    """Borra la pista de sesion con los mismos atributos con los que se creo."""
    response.delete_cookie(key=SESSION_HINT_COOKIE, path="/", secure=True, httponly=False, samesite="lax")


def apply_auth_cookies(response: Response, result: AuthTokensResult) -> dict[str, Any]:
    """Escribe las cookies HttpOnly de autenticacion y devuelve la carga estandar de TokenOut."""
    response.set_cookie(
        key="access_token",
        value=result.access_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=result.access_max_age,
    )
    if result.refresh_token is not None and result.refresh_max_age is not None:
        response.set_cookie(
            key="refresh_token",
            value=result.refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=result.refresh_max_age,
        )
        response.set_cookie(
            key=SESSION_HINT_COOKIE,
            value="1",
            httponly=False,
            secure=True,
            samesite="lax",
            path="/",
            max_age=result.refresh_max_age,
        )
    return {
        "access_token": "cookie",
        "token_type": "bearer",
        "requires_2fa": result.requires_2fa,
    }


def delete_auth_cookie(response: Response, key: str) -> None:
    """Borra una cookie de autenticacion con los mismos atributos de seguridad con los que se creo."""
    response.delete_cookie(key=key, secure=True, httponly=True, samesite="lax")
