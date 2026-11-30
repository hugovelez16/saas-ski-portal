"""Caso de uso: el usuario cambia su propia clave."""

from typing import Optional

from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException


class ChangeMyPasswordUseCase:
    def __init__(self, user_repo: UserRepositoryPort, hasher: PasswordHasherPort):
        self.user_repo = user_repo
        self.hasher = hasher

    async def execute(
        self,
        *,
        user_id: str,
        current_password: str,
        new_password: str,
        keep_refresh_token_hash: Optional[str] = None,
    ) -> None:
        current_hash = await self.user_repo.get_password_hash(user_id)
        if current_hash is None or not self.hasher.verify(current_password, current_hash):
            raise BadRequestException("Incorrect current password")
        await self.user_repo.set_password(
            user_id,
            self.hasher.hash(new_password),
            must_change_password=False,
            keep_refresh_token_hash=keep_refresh_token_hash,
        )
