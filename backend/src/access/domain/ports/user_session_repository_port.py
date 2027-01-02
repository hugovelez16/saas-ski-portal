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
    ) -> Optional[UserSession]:
        """Revoca la sesion viva de old_refresh_token (si se da) y crea la nueva en un unico commit.

        Con old_refresh_token, devuelve None sin crear nada si esa sesion ya no esta viva.
        """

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

    @abstractmethod
    async def rotate_in_place(self, *, refresh_token: str, new_refresh_token: str) -> bool:
        """Rota la huella de la sesion viva de refresh_token a new_refresh_token en una sola escritura condicional.

        Devuelve False si otra peticion ya roto el token o la sesion no esta viva.
        """

    @abstractmethod
    async def touch_within_grace(self, refresh_token: str) -> bool:
        """Actualiza last_active si refresh_token es el anterior a una rotacion dentro de la gracia."""

    @abstractmethod
    async def revoke_stale_for_device(self, *, user_id: str, device_name: str) -> int:
        """Revoca las sesiones activas del usuario con ese device_name inactivas mas de 7 dias; devuelve el numero."""


class UserSessionAdminPort(ABC):
    """Operaciones de administracion sobre las sesiones de un usuario ajeno (#745)."""

    @abstractmethod
    async def list_all_for_user(self, user_id: str) -> List[UserSession]:
        """Lista todas las sesiones del usuario, incluidas revocadas y caducadas; is_active indica si estan vivas."""

    @abstractmethod
    async def revoke_sessions(self, *, user_id: str, session_ids: List[str]) -> int:
        """Revoca las sesiones indicadas del usuario y confirma la transaccion; devuelve el numero revocado."""
