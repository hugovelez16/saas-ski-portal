"""Token del feed iCal por membresia (issue #128). Solo se persiste el hash; el token en claro no se guarda."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime


def hash_calendar_feed_token(raw_token: str) -> str:
    """Hash sha256 (hexadecimal) del token en claro. Es lo unico que se guarda y se busca."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def generate_calendar_feed_token() -> tuple[str, str]:
    """Devuelve (token en claro, hash del token). El token en claro se muestra al usuario una sola vez."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_calendar_feed_token(raw_token)


@dataclass
class CalendarFeedToken:
    user_id: str
    company_id: str
    token_hash: str
    created_at: datetime | None = None
