"""Caso de uso: empresas del usuario autenticado."""

from typing import List

from src.company.application.use_cases.common import CompanyView
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort


class ListMyCompaniesUseCase:
    def __init__(self, company_repo: CompanyRepositoryPort, member_repo: CompanyMemberRepositoryPort):
        self.company_repo = company_repo
        self.member_repo = member_repo

    async def execute(self, *, user_id: str) -> List[CompanyView]:
        """Membresias activas del usuario en empresas activas (`R-ACC-81`)."""
        views: List[CompanyView] = []
        for member in await self.member_repo.list_companies_by_user(user_id):
            if not member.is_active:
                continue
            company = await self.company_repo.get_by_id(member.company_id)
            if company is None or not company.is_active:
                continue
            views.append(CompanyView(company=company, member=member, role=member.role.value))
        return views

    async def execute_view_as(self, *, company_id: str, role: str) -> List[CompanyView]:
        """PA en "ver como": solo la empresa del token, con el rol simulado (`R-ACC-48`).

        No filtra por `is_active`: el PA revisa tambien empresas suspendidas, igual que en
        `access_policy.authorize_company`, y "ver como" sigue siendo de solo lectura.
        """
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            return []
        return [CompanyView(company=company, member=None, role=role)]
