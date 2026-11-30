"""Caso de uso: leer un usuario (PA o manager de su empresa activa)."""

import access_policy

from src.access.application.use_cases.user.common import load_user
from src.access.domain.entities.user import User
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import UnauthorizedDomainActionException


class GetUserUseCase:
    def __init__(self, user_repo: UserRepositoryPort):
        self.user_repo = user_repo

    async def execute(self, *, user_id: str, actor_can_manage: bool) -> User:
        """El 403 precede al 404 para no revelar si el usuario existe."""
        if not actor_can_manage:
            raise UnauthorizedDomainActionException(access_policy.MSG_FORBIDDEN)
        return await load_user(self.user_repo, user_id)
