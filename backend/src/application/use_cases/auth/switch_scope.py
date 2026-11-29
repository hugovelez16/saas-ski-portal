"""Caso de uso: cambio de empresa activa (`switch-scope`) emitiendo nuevos tokens."""

from datetime import UTC, datetime
from typing import Optional

import access_policy
from application.use_cases.auth.models import AuthTokensResult
from domain.entities.user import User
from domain.exceptions.domain_exceptions import (
    AuthenticationException,
    BadRequestException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)
from domain.ports.auth_ports import TokenServicePort
from domain.ports.repositories.company_repository_port import (
    CompanyMemberRepositoryPort,
    CompanyRepositoryPort,
)
from domain.ports.repositories.user_session_repository_port import UserSessionRepositoryPort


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

    async def _validate_member_switch(
        self, *, user_id: str, company_id: Optional[str], view_as: Optional[str]
    ) -> None:
        if view_as is not None:
            raise UnauthorizedDomainActionException(
                "Solo el administrador de la plataforma puede usar 'ver como'"
            )
        if company_id is None:
            raise BadRequestException("company_id is required")

        company = await self.company_repo.get_by_id(company_id)
        membership = await self.member_repo.get_active_membership(user_id, company_id)
        # Anti-enumeracion: inexistente, ajena o sin membresia activa responden igual (R-ACC-61).
        if company is None or membership is None:
            raise UnauthorizedDomainActionException(access_policy.MSG_NO_ACCESS)
        if not company.is_active:
            raise UnauthorizedDomainActionException(access_policy.MSG_SUSPENDED)

    async def execute(
        self,
        *,
        user: User,
        company_id: Optional[str],
        view_as: Optional[str],
        token_scope: Optional[str],
        token_exp: Optional[float | int],
        admin_user_id: Optional[str],
        old_refresh_token: Optional[str],
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> AuthTokensResult:
        access_max_age = self.token_service.access_token_max_age_seconds()

        if token_scope == "impersonated":
            await self._validate_member_switch(user_id=user.id, company_id=company_id, view_as=view_as)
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
            if company_id is None:
                if view_as is not None:
                    raise ValidationDomainException("view_as requires company_id")
                access_token, refresh_token = self.token_service.generate_user_tokens(
                    user.id,
                    force_none=True,
                    scope=token_scope,
                )
            else:
                if await self.company_repo.get_by_id(company_id) is None:
                    raise EntityNotFoundException("Empresa no encontrada")
                access_token, refresh_token = self.token_service.generate_user_tokens(
                    user.id,
                    company_id=company_id,
                    scope=token_scope,
                    view_as=view_as,
                )
        else:
            await self._validate_member_switch(user_id=user.id, company_id=company_id, view_as=view_as)
            access_token, refresh_token = self.token_service.generate_user_tokens(
                user.id,
                company_id=company_id,
                scope=token_scope,
            )

        old_session = (
            await self.session_repo.get_active_by_refresh_token(old_refresh_token)
            if old_refresh_token
            else None
        )
        if old_session is not None and str(old_session.user_id) != str(user.id):
            old_session = None
        if old_session is not None and old_refresh_token:
            await self.session_repo.revoke_by_refresh_token(old_refresh_token)

        await self.session_repo.create(
            user_id=user.id,
            refresh_token=refresh_token,
            device_name=old_session.device_name if old_session else device_name,
            ip_address=ip_address,
        )
        return AuthTokensResult(
            access_token=access_token,
            refresh_token=refresh_token,
            requires_2fa=False,
            access_max_age=access_max_age,
            refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
        )
