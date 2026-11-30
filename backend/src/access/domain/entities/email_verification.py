"""Entidad de dominio EmailVerificationToken: enlace de un solo uso para confirmar el correo."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Optional

EMAIL_VERIFICATION_TTL_HOURS = 24


def hash_verification_token(raw_token: str) -> str:
    """Devuelve el hash SHA-256 hexadecimal del token de verificacion."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_verification_token() -> tuple[str, str]:
    """Genera un par (token_en_claro, token_hash_sha256) criptograficamente seguro."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_verification_token(raw_token)


def ensure_utc(dt: datetime) -> datetime:
    """Normaliza una fecha a UTC consciente (compatibilidad con SQLite si llega naive)."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


@dataclass
class EmailVerificationToken:
    user_id: str
    token_hash: str
    expires_at: datetime
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    used_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    @classmethod
    def default_expires_at(cls, now: Optional[datetime] = None) -> datetime:
        base = ensure_utc(now) if now is not None else datetime.now(UTC)
        return base + timedelta(hours=EMAIL_VERIFICATION_TTL_HOURS)

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        ref = ensure_utc(now) if now is not None else datetime.now(UTC)
        return ensure_utc(self.expires_at) <= ref

    def is_used(self) -> bool:
        return self.used_at is not None
