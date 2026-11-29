"""Caso de uso: fin de suplantacion y restauracion de la sesion del administrador."""

from typing import Optional

from application.use_cases.auth.models import StopImpersonationResult
from audit import AuditAction
from domain.ports.audit_port import AuditLogPort
from domain.ports.auth_ports import TokenServicePort
from domain.ports.repositories.user_repository_port import UserRepositoryPort


class StopImpersonationUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        token_service: TokenServicePort,
        audit_log: AuditLogPort,
    ):
        self.user_repo = user_repo
        self.token_service = token_service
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
