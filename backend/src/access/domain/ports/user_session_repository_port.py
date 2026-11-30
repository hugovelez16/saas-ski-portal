"""Puerto de repositorio para sesiones de usuario (`user_sessions`)."""

from abc import ABC, abstractmethod
from typing import List, Optional

from src.access.domain.entities.user_session import UserSession


class UserSessionRepositoryPort(ABC):
    @abstractmethod
    async def create(
        self,
        *,
        user_id: str,
        refresh_token: str,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> UserSession:
        """Persiste una nueva sesion asociada al hash del refresh token."""

    @abstractmethod
    async def rotate(
        self,
        *,
        old_refresh_token: Optional[str],
        user_id: str,
        refresh_token: str,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> UserSession:
        """Revoca la sesion activa de old_refresh_token (si se da) y crea la nueva en un unico commit."""

    @abstractmethod
    async def get_active_by_refresh_token(self, refresh_token: str) -> Optional[UserSession]:
        """Devuelve la sesion activa, no revocada y no caducada para el refresh token."""

    @abstractmethod
    async def revoke_by_refresh_token(self, refresh_token: str) -> bool:
        """Marca como revocada la sesion asociada al refresh token."""

    @abstractmethod
    async def list_active_for_user(self, user_id: str) -> List[UserSession]:
        """Lista las sesiones activas, no revocadas y no caducadas del usuario."""

    @abstractmethod
    async def revoke_by_id_for_user(self, session_id: str, user_id: str) -> bool:
        """Revoca una sesion del usuario por su ID; devuelve False si no existe o es ajena."""
