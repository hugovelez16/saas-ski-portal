"""Caso de uso: desactivar el 2FA propio tras validar un codigo TOTP."""

from domain.entities.user import User
from domain.exceptions.domain_exceptions import BadRequestException
from domain.ports.auth_ports import TotpServicePort
from domain.ports.repositories.user_repository_port import UserRepositoryPort


class DisableTwoFactorUseCase:
    def __init__(self, user_repo: UserRepositoryPort, totp_service: TotpServicePort):
        self.user_repo = user_repo
        self.totp_service = totp_service

    async def execute(self, *, user: User, code: str) -> None:
        otp_secret = await self.user_repo.get_otp_secret(user.id)
        if not user.is_2fa_enabled or not otp_secret:
            raise BadRequestException("2FA not enabled for this user")

        if not self.totp_service.verify_protected(user.id, otp_secret, code):
            raise BadRequestException("Invalid verification code")

        await self.user_repo.clear_two_factor(user.id)
