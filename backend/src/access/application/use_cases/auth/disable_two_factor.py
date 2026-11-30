"""Caso de uso: desactivar el 2FA propio tras validar un codigo TOTP."""

from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TotpServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException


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
