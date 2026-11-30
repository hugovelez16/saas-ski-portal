"""Caso de uso: verificacion del segundo factor TOTP tras un login con `2fa_pending`."""

from typing import Optional

from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TokenBlacklistPort, TotpServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException, UnauthorizedDomainActionException


class VerifyTwoFactorUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        totp_service: TotpServicePort,
        blacklist: TokenBlacklistPort,
        issue_session: IssueAuthSessionUseCase,
    ):
        self.user_repo = user_repo
        self.totp_service = totp_service
        self.blacklist = blacklist
        self.issue_session = issue_session

    async def execute(
        self,
        *,
        user: User,
        token_scope: Optional[str],
        code: str,
        pending_token: Optional[str] = None,
        company_id: Optional[str] = None,
        device_name: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> AuthTokensResult:
        if token_scope != "2fa_pending":
            raise UnauthorizedDomainActionException("Se requiere un token de verificacion 2FA")

        otp_secret = await self.user_repo.get_otp_secret(user.id)
        if not user.is_2fa_enabled or not otp_secret:
            raise BadRequestException("2FA not enabled for this user")

        if not self.totp_service.verify_protected(user.id, otp_secret, code):
            raise BadRequestException("Invalid verification code")

        if pending_token:
            self.blacklist.blacklist_access_token(pending_token, min_ttl=1)

        return await self.issue_session.execute(
            user=user,
            company_id=company_id,
            device_name=device_name,
            ip_address=ip_address,
            skip_2fa=True,
        )
