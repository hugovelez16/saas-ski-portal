"""Limites anti-abuso del registro publico por correo (R-ACC-90, issue #201)."""

import hashlib

from src.access.domain.ports.rate_limiter_port import RateLimiterPort

EMAIL_LIMIT = 3
EMAIL_WINDOW_SECONDS = 3600


def email_limit_key(action: str, normalized_email: str) -> str:
    """Clave del contador por accion y correo; el correo se guarda como hash SHA-256, nunca en claro."""
    digest = hashlib.sha256(normalized_email.encode()).hexdigest()
    return f"abuse:{action}:email:{digest}"


def enforce_email_limit(limiter: RateLimiterPort, action: str, normalized_email: str) -> None:
    """Cuenta un intento de `action` para el correo y lanza RateLimitExceededException si supera el limite."""
    limiter.hit(email_limit_key(action, normalized_email), limit=EMAIL_LIMIT, window_seconds=EMAIL_WINDOW_SECONDS)
