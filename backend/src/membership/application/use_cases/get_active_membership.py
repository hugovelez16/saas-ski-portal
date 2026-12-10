"""Caso de uso: lectura de membresia activa de un usuario en una empresa concreta."""

from typing import Optional

from src.membership.domain.entities.company_member import CompanyMember
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort


class GetActiveMembershipUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort):
        self.member_repo = member_repo

    async def execute(self, *, user_id: str, company_id: str) -> Optional[CompanyMember]:
        """Devuelve la membresia activa para `(user_id, company_id)` o None (R-ACC-61)."""
        member = await self.member_repo.get_active_membership(user_id, company_id)
        if member is None or not member.is_active or member.user_id != user_id or member.company_id != company_id:
            return None
        return member
