"""Caso de uso: renovacion del access token a partir del refresh token en cookie HttpOnly."""

from typing import Optional

from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.ports.auth_ports import TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.shared.domain.domain_exceptions import AuthenticationException


class RefreshSessionUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        session_repo: UserSessionRepositoryPort,
        company_repo: CompanyRepositoryPort,
        token_service: TokenServicePort,
    ):
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.company_repo = company_repo
        self.token_service = token_service

    async def execute(self, *, refresh_token: Optional[str]) -> AuthTokensResult:
        if not refresh_token:
            raise AuthenticationException("Refresh token missing")

        session = await self.session_repo.get_active_by_refresh_token(refresh_token)
        if not session:
            raise AuthenticationException("Invalid or revoked session")

        payload = self.token_service.decode_refresh_token(refresh_token)
        if payload is None:
            await self.session_repo.revoke_by_refresh_token(refresh_token)
            raise AuthenticationException("Token expired or corrupted")

        user = await self.user_repo.get_by_id(payload.user_id)
        if not user:
            raise AuthenticationException("User not found")
        if user.is_active is False:
            await self.session_repo.revoke_by_refresh_token(refresh_token)
            raise AuthenticationException("Cuenta desactivada")
        if payload.scope == "impersonated":
            await self.session_repo.revoke_by_refresh_token(refresh_token)
            raise AuthenticationException("Una sesion impersonada no se puede renovar")

        raw_cid = payload.company_id
        raw_view_as = payload.view_as
        if user.is_platform_admin and raw_cid and await self.company_repo.get_by_id(raw_cid) is None:
            raw_cid = None
            raw_view_as = None

        new_access_token, new_refresh_token = self.token_service.generate_user_tokens(
            user.id,
            company_id=raw_cid,
            scope=payload.scope,
            view_as=raw_view_as,
        )
        access_max_age = self.token_service.access_token_max_age_seconds()
        if await self.session_repo.rotate_in_place(refresh_token=refresh_token, new_refresh_token=new_refresh_token):
            return AuthTokensResult(
                access_token=new_access_token,
                refresh_token=new_refresh_token,
                requires_2fa=False,
                access_max_age=access_max_age,
                refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
            )
        # Token anterior dentro de la gracia: no se reescribe la cookie refresh, porque las respuestas
        # pueden llegar desordenadas y pisar la vigente.
        if not await self.session_repo.touch_within_grace(refresh_token):
            raise AuthenticationException("Invalid or revoked session")
        return AuthTokensResult(
            access_token=new_access_token,
            refresh_token=None,
            requires_2fa=False,
            access_max_age=access_max_age,
            refresh_max_age=None,
        )
