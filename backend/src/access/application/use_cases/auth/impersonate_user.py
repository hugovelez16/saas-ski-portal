"""Caso de uso: inicio de suplantacion de solo lectura por el administrador de plataforma."""

from typing import Optional

from audit import AuditAction

from src.access.application.use_cases.auth.models import AuthTokensResult, ImpersonationResult
from src.access.domain.ports.auth_ports import TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, UnauthorizedDomainActionException


class ImpersonateUserUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        session_repo: UserSessionRepositoryPort,
        token_service: TokenServicePort,
        audit_log: AuditLogPort,
    ):
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.token_service = token_service
        self.audit_log = audit_log

    async def execute(
        self,
        *,
        admin_user_id: str,
        admin_email: str,
        target_user_id: str,
        current_access_token: Optional[str],
        current_refresh_token: Optional[str],
        existing_admin_refresh_token: Optional[str],
        ip_address: Optional[str],
    ) -> ImpersonationResult:
        target_user = await self.user_repo.get_by_id(target_user_id)
        if target_user is None:
            raise EntityNotFoundException("Target user not found")
        if target_user.id == admin_user_id:
            raise UnauthorizedDomainActionException("No puedes suplantarte a ti mismo")
        if target_user.is_platform_admin:
            raise UnauthorizedDomainActionException("No se puede suplantar a un administrador de la plataforma")

        access_token, refresh_token, access_max_age = self.token_service.create_impersonation_tokens(
            target_user_id=target_user.id,
            admin_user_id=admin_user_id,
            resolve_company=True,
        )

        # Auditar antes de crear la sesion para confirmar ambos en la misma transaccion.
        await self.audit_log.record(
            action=AuditAction.IMPERSONATION_STARTED,
            actor_id=admin_user_id,
            target_user_id=target_user.id,
            extra={"target_email": target_user.email},
        )
        await self.session_repo.create(
            user_id=target_user.id,
            refresh_token=refresh_token,
            device_name=f"IMPERSONATED by Admin ({admin_email})",
            ip_address=ip_address,
        )

        backup_access: Optional[str] = None
        backup_refresh: Optional[str] = None
        if current_access_token and current_refresh_token and not existing_admin_refresh_token:
            backup_access = current_access_token
            backup_refresh = current_refresh_token

        return ImpersonationResult(
            tokens=AuthTokensResult(
                access_token=access_token,
                refresh_token=refresh_token,
                requires_2fa=False,
                access_max_age=access_max_age,
                refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
            ),
            backup_access_token=backup_access,
            backup_refresh_token=backup_refresh,
            backup_access_max_age=self.token_service.access_token_max_age_seconds(),
            backup_refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
        )
