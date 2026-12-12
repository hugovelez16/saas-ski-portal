"""
Entidad de Dominio User: Representa la identidad de un usuario en el sistema.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class UserRole(str, Enum):
    ADMIN = "admin"
    USER = "user"


@dataclass
class User:
    id: str
    email: str
    first_name: str = ""
    last_name: str = ""
    is_active: bool = True
    role: UserRole = UserRole.USER
    must_change_password: bool = False
    has_password: bool = True
    is_2fa_enabled: bool = False
    has_otp_secret: bool = False
    email_verified_at: Optional[datetime] = None
    google_sub: Optional[str] = None
    created_at: Optional[datetime] = None

    @property
    def full_name(self) -> str:
        names = [self.first_name, self.last_name]
        return " ".join([n for n in names if n]).strip()

    @property
    def is_platform_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    def activate(self) -> None:
        self.is_active = True

    def deactivate(self) -> None:
        self.is_active = False
