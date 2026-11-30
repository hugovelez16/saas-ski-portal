"""Caso de uso: fin de suplantacion y restauracion de la sesion del administrador."""

from typing import Optional

from audit import AuditAction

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
        # Un unico extract por token: el primero valido (en orden access, refresh) fija admin y objetivo.
        ids_by_token = {
            t: self.token_service.extract_impersonation_ids([t]) for t in (access_token, refresh_token) if t
        }
        impersonation_tokens = [t for t, ids in ids_by_token.items() if ids is not None]
        impersonation_ids = next((ids for ids in ids_by_token.values() if ids is not None), None)
        # R-ACC-67: el jti en la lista negra marca la suplantacion como terminada; si ya lo estaba, no se
        # vuelve a auditar.
        already_ended = any(self.blacklist.is_blacklisted(t) for t in impersonation_tokens)
        if impersonation_ids is not None and not already_ended:
            admin_id, target_id = impersonation_ids
            admin_exists = await self.user_repo.get_by_id(admin_id) is not None
            await self.audit_log.record(
                action=AuditAction.IMPERSONATION_ENDED,
                actor_id=admin_id if admin_exists else None,
                target_user_id=target_id,
            )
            await self.audit_log.commit()

        # La lista negra se aplica siempre que haya tokens de suplantacion (es idempotente): un refresh nuevo
        # debe quedar invalidado aunque el access ya estuviera registrado y no se audite de nuevo.
        if impersonation_tokens:
            min_ttl = self.token_service.refresh_token_max_age_seconds()
            for token in impersonation_tokens:
                self.blacklist.blacklist_access_token(token, min_ttl=min_ttl)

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
