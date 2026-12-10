"""Caso de uso: fin de suplantacion y restauracion de la sesion del administrador."""

from typing import Optional

from src.access.application.use_cases.auth.impersonation_end import end_impersonation
from src.access.application.use_cases.auth.models import StopImpersonationResult
from src.access.domain.ports.auth_ports import TokenBlacklistPort, TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort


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
        impersonation_ids, impersonation_tokens = await end_impersonation(
            access_token=access_token,
            refresh_token=refresh_token,
            token_service=self.token_service,
            blacklist=self.blacklist,
            user_repo=self.user_repo,
            audit_log=self.audit_log,
        )

        # El refresh de suplantacion revoca su sesion; la operacion es idempotente.
        if refresh_token in impersonation_tokens:
            await self.session_repo.revoke_by_refresh_token(refresh_token)

        # Defensa en profundidad: un access de respaldo revocado no se devuelve como cookie.
        restored = (
            impersonation_ids is not None
            and bool(admin_access_token)
            and bool(admin_refresh_token)
            and not self.blacklist.is_blacklisted(admin_access_token or "")
            and self.token_service.extract_session_owner_id(admin_access_token, admin_refresh_token)
            == impersonation_ids[0]
        )
        if not restored:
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
