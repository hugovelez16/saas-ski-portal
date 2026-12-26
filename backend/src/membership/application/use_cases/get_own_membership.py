"""Caso de uso: lectura de la membresia propia del usuario autenticado (la politica de acceso la decide el router)."""

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.application.use_cases.common import MSG_MEMBER_NOT_FOUND, MemberDetail
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class GetOwnMembershipUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort, user_repo: UserRepositoryPort):
        self.member_repo = member_repo
        self.user_repo = user_repo

    async def execute(self, *, company_id: str, user_id: str) -> MemberDetail:
        member = await self.member_repo.get_membership(user_id, company_id)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)
        return MemberDetail(member=member, user=await self.user_repo.get_by_id(user_id))
