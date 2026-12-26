"""Limites anti-abuso del registro publico por correo (R-ACC-90, issue #201) y senales al PA (issue #470)."""

import hashlib

from contracts import validate_not_disposable_email

from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.registration_abuse_signal_port import RegistrationAbuseSignalPort
from src.shared.domain.domain_exceptions import DisposableEmailException, RateLimitExceededException

EMAIL_LIMIT = 3
EMAIL_WINDOW_SECONDS = 3600


def email_limit_key(action: str, normalized_email: str) -> str:
    """Clave del contador por accion y correo; el correo se guarda como hash SHA-256, nunca en claro."""
    digest = hashlib.sha256(normalized_email.encode()).hexdigest()
    return f"abuse:{action}:email:{digest}"


def enforce_email_limit(limiter: RateLimiterPort, action: str, normalized_email: str) -> None:
    """Cuenta un intento de `action` para el correo y lanza RateLimitExceededException si supera el limite."""
    limiter.hit(email_limit_key(action, normalized_email), limit=EMAIL_LIMIT, window_seconds=EMAIL_WINDOW_SECONDS)


async def check_registration_abuse(
    limiter: RateLimiterPort,
    action: str,
    normalized_email: str,
    signal: RegistrationAbuseSignalPort | None = None,
) -> None:
    """Comprueba dominio desechable y limite por correo de register o resend, avisando al PA de cada rechazo.

    Un dominio desechable lanza DisposableEmailException sin contar para el limite (R-ACC-92). Un 429 se avisa y
    se relanza sin cambios (R-ACC-90).
    """
    try:
        validate_not_disposable_email(normalized_email)
    except ValueError as exc:
        if signal is not None:
            await signal.disposable_blocked()
        raise DisposableEmailException(str(exc)) from exc
    try:
        enforce_email_limit(limiter, action, normalized_email)
    except RateLimitExceededException:
        if signal is not None:
            await signal.rate_limited()
        raise
