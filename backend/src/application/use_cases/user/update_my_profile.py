"""Caso de uso: el usuario edita su nombre y apellidos."""

from application.use_cases.user.common import load_user
from domain.entities.user import User
from domain.ports.repositories.user_repository_port import UserRepositoryPort

PROFILE_FIELDS = ("first_name", "last_name")


class UpdateMyProfileUseCase:
    def __init__(self, user_repo: UserRepositoryPort):
        self.user_repo = user_repo

    async def execute(self, *, user_id: str, changes: dict) -> User:
        """Un nombre null o ausente no borra el valor actual (M4); solo se admiten nombre y apellidos."""
        user = await load_user(self.user_repo, user_id)
        for field in PROFILE_FIELDS:
            if changes.get(field) is not None:
                setattr(user, field, changes[field])
        return await self.user_repo.save(user)
