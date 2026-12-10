"""Caso de uso: listar usuarios de la plataforma (solo PA, comprobado en el router)."""

from src.access.domain.entities.user import User
from src.access.domain.ports.user_repository_port import UserRepositoryPort


class ListUsersUseCase:
    def __init__(self, user_repo: UserRepositoryPort):
        self.user_repo = user_repo

    async def execute(self, *, skip: int = 0, limit: int = 100) -> list[User]:
        return await self.user_repo.list_users(skip=skip, limit=limit)
