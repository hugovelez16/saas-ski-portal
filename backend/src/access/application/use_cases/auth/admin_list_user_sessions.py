"""Caso de uso: listar todas las sesiones de un usuario desde administracion de plataforma (#745)."""

from typing import List

from audit import AuditAction

from src.access.application.use_cases.user.common import load_user
from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionAdminPort
from src.audit.domain.ports.audit_port import AuditLogPort


class AdminListUserSessionsUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        session_repo: UserSessionAdminPort,
        audit_log: AuditLogPort,
    ):
        self.user_repo = user_repo
        self.session_repo = session_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: str, user_id: str) -> List[UserSession]:
        """Audita la consulta y confirma; si el commit falla, la excepcion se propaga sin devolver datos."""
        user = await load_user(self.user_repo, user_id)
        sessions = await self.session_repo.list_all_for_user(user.id)

        await self.audit_log.record(
            action=AuditAction.USER_SESSIONS_VIEWED,
            actor_id=actor_id,
            target_user_id=user.id,
            extra={"session_count": len(sessions)},
        )
        await self.audit_log.commit()
        return sessions
