"""Caso de uso: listar las sesiones activas del usuario autenticado."""

from typing import List

from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort


class ListSessionsUseCase:
    def __init__(self, session_repo: UserSessionRepositoryPort):
        self.session_repo = session_repo

    async def execute(self, *, user_id: str) -> List[UserSession]:
        return await self.session_repo.list_active_for_user(user_id)
