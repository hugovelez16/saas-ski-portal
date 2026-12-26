"""Respuesta 422 por correo de dominio desechable en /v2/auth (R-ACC-92, issue #470).

La regla vive en el caso de uso (para contar el rechazo); aqui se reproduce el cuerpo que daba la validacion de
pydantic en RegisterIn y ResendVerificationIn, para que el cliente no note cambios.
"""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from src.shared.domain.domain_exceptions import DisposableEmailException


async def disposable_email_error(request: Request, exc: DisposableEmailException) -> RequestValidationError:
    """Error de validacion del campo `email` con `input` tal cual lo envio el cliente."""
    email = (await request.json())["email"]
    return RequestValidationError(
        [
            {
                "type": "value_error",
                "loc": ("body", "email"),
                "msg": f"Value error, {exc.message}",
                "input": email,
                "ctx": {"error": ValueError(exc.message)},
            }
        ]
    )
