"""Caso de uso: banderas de membresia del perfil propio (`GET /v2/me`)."""

from src.membership.application.use_cases.get_user_membership_flags import (
    GetUserMembershipFlagsUseCase,
    UserMembershipFlags,
)
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort


class GetMyProfileUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort):
        self.flags_use_case = GetUserMembershipFlagsUseCase(member_repo)

    async def execute(self, *, user_id: str) -> UserMembershipFlags:
        return await self.flags_use_case.execute(user_id=user_id)
