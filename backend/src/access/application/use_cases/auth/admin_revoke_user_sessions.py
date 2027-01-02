"""Caso de uso: revocar una o todas las sesiones vivas de un usuario desde administracion de plataforma (#745)."""

from typing import Optional

from audit import AuditAction

from src.access.application.use_cases.user.common import load_user
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionAdminPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class AdminRevokeUserSessionsUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        session_repo: UserSessionAdminPort,
        audit_log: AuditLogPort,
    ):
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: str, user_id: str, session_id: Optional[str] = None) -> int:
        """Revoca la sesion indicada o todas las vivas. Audita antes de revocar (misma transaccion).

        Sin sesiones vivas que revocar devuelve 0 sin auditar ni escribir.
        """
        user = await load_user(self.user_repo, user_id)
        sessions = await self.session_repo.list_all_for_user(user.id)

        if session_id is not None:
            sessions = [s for s in sessions if str(s.id) == str(session_id)]
            if not sessions:
                raise EntityNotFoundException("Session not found")

        target_ids = [str(s.id) for s in sessions if s.is_active]
        if not target_ids:
            return 0

        await self.audit_log.record(
            action=AuditAction.USER_SESSIONS_REVOKED,
            actor_id=actor_id,
            target_user_id=user.id,
            extra={"session_ids": target_ids},
        )
        return await self.session_repo.revoke_sessions(user_id=user.id, session_ids=target_ids)
