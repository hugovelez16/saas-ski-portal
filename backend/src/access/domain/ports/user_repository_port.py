"""
Puerto de Repositorio para la Entidad User.
Define el contrato abstracto de persistencia independiente del ORM o motor de base de datos.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional

from src.access.domain.entities.user import User


class UserRepositoryPort(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: str, *, for_update: bool = False) -> Optional[User]:
        """Recupera un usuario por id; con `for_update` bloquea su fila hasta el commit de la transaccion."""

    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_by_google_sub(self, subject: str) -> Optional[User]:
        """Usuario ligado a ese `sub` de Google, o None."""

    @abstractmethod
    async def link_google_sub(self, user_id: str, subject: str, *, commit: bool = True) -> bool:
        """Guarda el `sub` de Google si el usuario no tenia; True si tras la operacion el guardado es `subject`, False si ya tenia otro o si el `sub` esta ligado a otra cuenta (si el conflicto salta en la restriccion unica, revierte la transaccion, tambien con `commit=False`)."""

    @abstractmethod
    async def list_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        pass

    @abstractmethod
    async def save(self, user: User) -> User:
        """Persiste nombre, apellido, email, rol, is_active y must_change_password; confirma la transaccion."""

    @abstractmethod
    async def update_status(self, user_id: str, is_active: bool) -> Optional[User]:
        pass

    @abstractmethod
    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        """Cuenta los PA activos; con `for_update` bloquea sus filas hasta el commit de la transaccion."""

    @abstractmethod
    async def add(
        self,
        *,
        email: str,
        first_name: Optional[str],
        last_name: Optional[str],
        hashed_password: str,
        must_change_password: bool,
        has_password: bool = True,
        verified: bool = True,
        commit: bool = True,
    ) -> User:
        """Crea un usuario con rol user; con `commit=False` solo hace flush en la transaccion."""

    async def rollback(self) -> None:
        """Revierte la transaccion en curso; por defecto no hace nada."""
        return None

    @abstractmethod
    async def mark_email_verified(self, user_id: str, verified_at: datetime, *, commit: bool = True) -> None:
        """Marca `email_verified_at` del usuario si aun no estaba verificado."""

    @abstractmethod
    async def get_password_hash(self, user_id: str) -> Optional[str]:
        pass

    @abstractmethod
    async def set_password(
        self,
        user_id: str,
        hashed_password: str,
        *,
        must_change_password: bool,
        keep_refresh_token_hash: Optional[str] = None,
    ) -> None:
        """Cambia el hash, must_change_password y has_password=True, y revoca sesiones activas (salvo la indicada) en una sola transaccion."""

    @abstractmethod
    async def disable_two_factor(self, user_id: str) -> None:
        """Desactiva 2FA, borra el secreto y revoca las sesiones activas en una sola transaccion."""

    @abstractmethod
    async def get_otp_secret(self, user_id: str) -> Optional[str]:
        """Devuelve el secreto TOTP cifrado del usuario, o None si no tiene."""

    @abstractmethod
    async def set_two_factor_secret(self, user_id: str, encrypted_secret: str) -> None:
        """Guarda un secreto TOTP cifrado dejando is_2fa_enabled=False hasta verificarlo."""

    @abstractmethod
    async def enable_two_factor(self, user_id: str) -> None:
        """Activa el 2FA del usuario tras verificar un codigo TOTP valido."""

    @abstractmethod
    async def clear_two_factor(self, user_id: str) -> None:
        """Desactiva 2FA y borra el secreto sin revocar las sesiones activas."""

    @abstractmethod
    async def release_locks(self) -> None:
        """Cierra la transaccion abierta sin confirmar nada y libera los bloqueos de `get_by_id(for_update=True)` y `count_active_platform_admins(for_update=True)`."""
