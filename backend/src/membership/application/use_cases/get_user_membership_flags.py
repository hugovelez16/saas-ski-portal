"""Caso de uso: banderas de membresia activa de un usuario (`GET /users/me`)."""

from dataclasses import dataclass

from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort


@dataclass(frozen=True)
class UserMembershipFlags:
    is_manager: bool
    is_active_worker: bool


class GetUserMembershipFlagsUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort):
        self.member_repo = member_repo

    async def execute(self, *, user_id: str) -> UserMembershipFlags:
        memberships = await self.member_repo.list_companies_by_user(user_id, is_active=True)
        active = [member for member in memberships if member.is_active]
        return UserMembershipFlags(
            is_manager=any(member.is_manager for member in active),
            is_active_worker=len(active) > 0,
        )
