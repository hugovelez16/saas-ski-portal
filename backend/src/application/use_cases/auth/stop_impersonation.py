"""Caso de uso: fin de suplantacion y restauracion de la sesion del administrador."""

from typing import Optional

from application.use_cases.auth.models import StopImpersonationResult
from audit import AuditAction
from domain.ports.audit_port import AuditLogPort
from domain.ports.auth_ports import TokenBlacklistPort, TokenServicePort
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.ports.repositories.user_session_repository_port import UserSessionRepositoryPort


class StopImpersonationUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        session_repo: UserSessionRepositoryPort,
        token_service: TokenServicePort,
        blacklist: TokenBlacklistPort,
        audit_log: AuditLogPort,
    ):
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.token_service = token_service
        self.blacklist = blacklist
        self.audit_log = audit_log

    async def execute(
        self,
        *,
        access_token: Optional[str],
        refresh_token: Optional[str],
        admin_access_token: Optional[str],
        admin_refresh_token: Optional[str],
    ) -> StopImpersonationResult:
        impersonation_ids = self.token_service.extract_impersonation_ids([access_token, refresh_token])
        if impersonation_ids is not None:
            admin_id, target_id = impersonation_ids
            admin_exists = await self.user_repo.get_by_id(admin_id) is not None
            await self.audit_log.record(
                action=AuditAction.IMPERSONATION_ENDED,
                actor_id=admin_id if admin_exists else None,
                target_user_id=target_id,
            )
            await self.audit_log.commit()

        # Los tokens de suplantacion se invalidan: el access va a la lista negra y el refresh revoca su sesion.
        if self.token_service.extract_impersonation_ids([access_token]) is not None:
            self.blacklist.blacklist_access_token(access_token)
        if self.token_service.extract_impersonation_ids([refresh_token]) is not None:
            await self.session_repo.revoke_by_refresh_token(refresh_token)

        if not admin_access_token or not admin_refresh_token:
            return StopImpersonationResult(
                restored=False,
                message="Impersonation ended (no backup found)",
            )

        return StopImpersonationResult(
            restored=True,
            message="Returned to admin session",
            access_token=admin_access_token,
            refresh_token=admin_refresh_token,
            access_max_age=self.token_service.access_token_max_age_seconds(),
            refresh_max_age=self.token_service.refresh_token_max_age_seconds(),
        )
