"""Caso de uso: cambio de empresa activa (`switch-scope`) emitiendo nuevos tokens."""

from datetime import UTC, datetime
from typing import Optional

import access_policy

from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import TokenServicePort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import (
    AuthenticationException,
    BadRequestException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
)


class SwitchScopeUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        session_repo: UserSessionRepositoryPort,
        token_service: TokenServicePort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.session_repo = session_repo
        self.token_service = token_service

    async def _validate_member_switch(self, *, user_id: str, company_id: Optional[str]) -> None:
        if company_id is None:
            raise BadRequestException("company_id is required")

        company = await self.company_repo.get_by_id(company_id)
        membership = await self.member_repo.get_active_membership(user_id, company_id)
        # Anti-enumeracion: inexistente, ajena o sin membresia activa responden igual (R-ACC-61).
        if company is None or membership is None:
            raise UnauthorizedDomainActionException(access_policy.MSG_NO_ACCESS)
        if not company.is_active:
            raise UnauthorizedDomainActionException(access_policy.MSG_SUSPENDED)

    async def _platform_admin_tokens(
        self, user_id: str, company_id: Optional[str], token_scope: Optional[str]
    ) -> tuple[str, str]:
        if company_id is None:
            return self.token_service.generate_user_tokens(user_id, force_none=True, scope=token_scope)
        if await self.company_repo.get_by_id(company_id) is None:
            raise EntityNotFoundException("Empresa no encontrada")
        return self.token_service.generate_user_tokens(user_id, company_id=company_id, scope=token_scope)

    async def execute(
        self,
        *,
        user: User,
        company_id: Optional[str],
        token_scope: Optional[str],
        token_exp: Optional[float | int],
        admin_user_id: Optional[str],
        old_refresh_token: Optional[str],
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> AuthTokensResult:
        access_max_age = self.token_service.access_token_max_age_seconds()

        if token_scope == "impersonated":
            await self._validate_member_switch(user_id=user.id, company_id=company_id)
            if token_exp is None or not admin_user_id:
                raise AuthenticationException("Could not validate credentials")
            access_token, refresh_token, access_max_age = self.token_service.create_impersonation_tokens(
                target_user_id=user.id,
                admin_user_id=str(admin_user_id),
                company_id=company_id,
                expires_at=datetime.fromtimestamp(token_exp, UTC),
                resolve_company=False,
            )
        elif user.is_platform_admin:
            access_token, refresh_token = await self._platform_admin_tokens(user.id, company_id, token_scope)
        else:
            await self._validate_member_switch(user_id=user.id, company_id=company_id)
            access_token, refresh_token = self.token_service.generate_user_tokens(
                user.id, company_id=company_id, scope=token_scope
            )

        # Solo se renueva una sesion viva y propia: un access token vigente no reabre una cerrada (R-ACC-127).
        old_session = (
            await self.session_repo.get_active_by_refresh_token(old_refresh_token)
            if old_refresh_token
            else None
        )
        if old_session is None or str(old_session.user_id) != str(user.id):
            raise AuthenticationException("Could not validate credentials")

        new_session = await self.session_repo.rotate(
            old_refresh_token=old_refresh_token,
            user_id=user.id,
            refresh_token=refresh_token,
            device_name=old_session.device_name or device_name,
            ip_address=ip_address,
        )
        if new_session is None:
            raise AuthenticationException("Could not validate credentials")
        return AuthTokensResult(
            access_token=access_token,
            refresh_token=refresh_token,
            requires_2fa=False,
            access_max_age=access_max_age,
            refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
        )
