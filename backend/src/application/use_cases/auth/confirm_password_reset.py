"""Caso de uso: confirmar restablecimiento de contrasena con token de correo de un solo uso."""

from domain.exceptions.domain_exceptions import BadRequestException, EntityNotFoundException
from domain.ports.auth_ports import ResetTokenPort
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.ports.security_ports import PasswordHasherPort


class ConfirmPasswordResetUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        reset_tokens: ResetTokenPort,
        hasher: PasswordHasherPort,
    ):
        self.user_repo = user_repo
        self.reset_tokens = reset_tokens
        self.hasher = hasher

    async def execute(self, *, token: str, new_password: str) -> None:
        email = self.reset_tokens.verify_token(token)
        if not email:
            raise BadRequestException("Invalid or expired reset token.")

        user = await self.user_repo.get_by_email(email)
        if not user:
            raise EntityNotFoundException("User not found.")

        hashed_password = self.hasher.hash(new_password)
        await self.user_repo.set_password(user.id, hashed_password, must_change_password=False)
        self.reset_tokens.consume_token(token)
