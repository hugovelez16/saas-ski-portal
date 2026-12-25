"""Caso de uso: lectura de una empresa con la membresia de quien consulta (la autorizacion la decide el router)."""

from typing import Optional

from src.company.application.use_cases.common import MSG_NO_ACCESS, CompanyView, has_single_active_member
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import UnauthorizedDomainActionException


class GetCompanyUseCase:
    def __init__(self, company_repo: CompanyRepositoryPort, member_repo: CompanyMemberRepositoryPort):
        self.company_repo = company_repo
        self.member_repo = member_repo

    async def execute(self, *, company_id: str, user_id: str, role: Optional[str]) -> CompanyView:
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            # El router ya valido la existencia; esto solo cubre una carrera con un borrado.
            raise UnauthorizedDomainActionException(MSG_NO_ACCESS)
        member = await self.member_repo.get_membership(user_id, company_id)
        single = None
        if role == "worker" and not company.is_managed:
            single = await has_single_active_member(self.member_repo, company_id)
        return CompanyView(company=company, member=member, role=role, has_single_active_member=single)
