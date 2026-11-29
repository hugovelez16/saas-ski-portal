"""Caso de uso: revocar una sesion concreta del usuario autenticado."""

from domain.exceptions.domain_exceptions import EntityNotFoundException
from domain.ports.repositories.user_session_repository_port import UserSessionRepositoryPort


class RevokeSessionUseCase:
    def __init__(self, session_repo: UserSessionRepositoryPort):
        self.session_repo = session_repo

    async def execute(self, *, session_id: str, user_id: str) -> None:
        revoked = await self.session_repo.revoke_by_id_for_user(session_id, user_id)
        if not revoked:
            raise EntityNotFoundException("Session not found")
