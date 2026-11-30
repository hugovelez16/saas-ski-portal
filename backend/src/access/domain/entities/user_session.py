"""Entidad de dominio UserSession: representa una sesion activa o revocada de un usuario."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class UserSession:
    id: str
    user_id: str
    device_name: Optional[str] = None
    ip_address: Optional[str] = None
    is_active: bool = True
    last_active: Optional[datetime] = None
    created_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
