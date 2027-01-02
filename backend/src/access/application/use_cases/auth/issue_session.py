"""Punto unico de emision de sesion y cookies tras autenticar un usuario (#198, reutilizado por #200 y #202)."""

from typing import Optional

from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TokenServicePort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.shared.domain.domain_exceptions import UnauthorizedDomainActionException


class IssueAuthSessionUseCase:
    def __init__(self, session_repo: UserSessionRepositoryPort, token_service: TokenServicePort):
        self.session_repo = session_repo
        self.token_service = token_service

    async def execute(
        self,
        *,
        user: User,
        company_id: Optional[str] = None,
        device_name: Optional[str] = None,
        ip_address: Optional[str] = None,
        skip_2fa: bool = False,
    ) -> AuthTokensResult:
        if user.is_active is False:
            raise UnauthorizedDomainActionException("Cuenta desactivada. Contacta con el administrador")

        if not user.is_platform_admin and user.email_verified_at is None:
            raise UnauthorizedDomainActionException("Debes verificar tu correo electronico antes de iniciar sesion")

        if user.is_2fa_enabled and not skip_2fa:
            provisional_token = self.token_service.create_provisional_2fa_token(str(user.id), expires_minutes=5)
            return AuthTokensResult(
                access_token=provisional_token,
                refresh_token=None,
                requires_2fa=True,
                access_max_age=300,
                refresh_max_age=None,
            )

        access_token, refresh_token = self.token_service.generate_user_tokens(
            str(user.id),
            company_id=company_id,
            force_none=user.is_platform_admin,
        )
        if device_name:
            await self.session_repo.revoke_stale_for_device(user_id=str(user.id), device_name=device_name)
        await self.session_repo.create(
            user_id=str(user.id),
            refresh_token=refresh_token,
            device_name=device_name,
            ip_address=ip_address,
        )
        return AuthTokensResult(
            access_token=access_token,
            refresh_token=refresh_token,
            requires_2fa=False,
            access_max_age=self.token_service.access_token_max_age_seconds(),
            refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
        )
