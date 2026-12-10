"""Caso de uso: generar un secreto TOTP nuevo para el usuario (aun sin activar)."""

from src.access.application.use_cases.auth.models import TwoFactorSetupResult
from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TotpServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import ConflictException


class SetupTwoFactorUseCase:
    def __init__(self, user_repo: UserRepositoryPort, totp_service: TotpServicePort):
        self.user_repo = user_repo
        self.totp_service = totp_service

    async def execute(self, *, user: User) -> TwoFactorSetupResult:
        if user.is_2fa_enabled:
            raise ConflictException("El 2FA ya esta activo. Desactivalo antes de configurarlo de nuevo")

        secret = self.totp_service.generate_secret()
        encrypted = self.totp_service.encrypt_secret(secret)
        await self.user_repo.set_two_factor_secret(user.id, encrypted)
        uri = self.totp_service.get_provisioning_uri(secret, user.email)
        return TwoFactorSetupResult(secret=secret, qr_code_uri=uri)
