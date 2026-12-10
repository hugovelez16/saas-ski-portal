"""Caso de uso: comprobacion previa del limite de miembros del plan (R-MEM-24, R-MOD-22)."""

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.plan_limits import evaluate_member_addition
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort


class CheckMemberLimitUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo

    async def execute(
        self,
        *,
        company_id: str,
        target_role: CompanyRole = CompanyRole.WORKER,
        confirm_over_limit: bool = False,
    ) -> None:
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            return
        await evaluate_member_addition(
            company, self.member_repo, target_role=target_role, confirm_over_limit=confirm_over_limit
        )
