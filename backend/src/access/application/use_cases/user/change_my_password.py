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
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise BadRequestException("Incorrect current password")
        if not user.has_password:
            raise BadRequestException("Account has no password. Confirm by email to set your first password.")
        current_hash = await self.user_repo.get_password_hash(user_id)
        if not current_password or current_hash is None or not self.hasher.verify(current_password, current_hash):
            raise BadRequestException("Incorrect current password")
        await self.user_repo.set_password(
            user_id,
            self.hasher.hash(new_password),
            must_change_password=False,
            keep_refresh_token_hash=keep_refresh_token_hash,
        )
