"""Caso de uso: comprobacion previa del limite de miembros del plan (R-MEM-24, R-MOD-22)."""

from application.use_cases.company.plan_limits import ensure_member_limit_allows_addition
from domain.entities.company_member import CompanyRole
from domain.ports.repositories.company_repository_port import CompanyMemberRepositoryPort, CompanyRepositoryPort


class CheckMemberLimitUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo

    async def execute(self, *, company_id: str, target_role: CompanyRole = CompanyRole.WORKER) -> None:
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            return
        await ensure_member_limit_allows_addition(company, self.member_repo, target_role=target_role)
