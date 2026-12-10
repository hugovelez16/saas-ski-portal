"""Puerto de repositorio para tokens de verificacion de correo electronico."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from src.access.domain.entities.email_verification import EmailVerificationToken


class EmailVerificationRepositoryPort(ABC):
    @abstractmethod
    async def create_token(
        self, token: EmailVerificationToken, *, commit: bool = True
    ) -> EmailVerificationToken:
        """Persiste un token de verificacion; con `commit=False` solo hace flush en la transaccion."""

    @abstractmethod
    async def get_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> Optional[EmailVerificationToken]:
        """Busca un token por su hash SHA-256."""

    @abstractmethod
    async def invalidate_active_for_user(
        self, user_id: str, *, used_at: datetime, commit: bool = True
    ) -> None:
        """Marca como usados los tokens pendientes (`used_at IS NULL`) de un usuario."""

    @abstractmethod
    async def mark_used(self, token_id: str, *, used_at: datetime, commit: bool = True) -> None:
        """Marca un token concreto como usado."""

    @abstractmethod
    async def commit(self) -> None:
        """Confirma la transaccion en curso."""

    @abstractmethod
    async def rollback(self) -> None:
        """Revierte la transaccion en curso."""
