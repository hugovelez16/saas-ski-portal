"""Caso de uso: verificar el primer codigo TOTP y activar el 2FA del usuario."""

from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TotpServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException


class ActivateTwoFactorUseCase:
    def __init__(self, user_repo: UserRepositoryPort, totp_service: TotpServicePort):
        self.user_repo = user_repo
        self.totp_service = totp_service

    async def execute(self, *, user: User, code: str) -> None:
        otp_secret = await self.user_repo.get_otp_secret(user.id)
        if not otp_secret:
            raise BadRequestException("2FA setup not initiated")

        if not self.totp_service.verify_protected(user.id, otp_secret, code):
            raise BadRequestException("Invalid verification code")

        await self.user_repo.enable_two_factor(user.id)
