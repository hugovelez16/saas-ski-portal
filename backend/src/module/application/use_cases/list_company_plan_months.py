"""Caso de uso: meses del plan de una empresa (issue #279; autorizacion decidida por el router, solo PA)."""

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.application.use_cases.common import MSG_COMPANY_NOT_FOUND
from src.module.domain.entities.company_plan_month import CompanyPlanMonth
from src.module.domain.ports.company_plan_month_repository_port import CompanyPlanMonthRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class ListCompanyPlanMonthsUseCase:
    def __init__(self, company_repo: CompanyRepositoryPort, plan_month_repo: CompanyPlanMonthRepositoryPort):
        self.company_repo = company_repo
        self.plan_month_repo = plan_month_repo

    async def execute(self, company_id) -> list[CompanyPlanMonth]:
        """Meses de la empresa ordenados por `month` ascendente; empresa inexistente lanza 404."""
        company = await self.company_repo.get_by_id(str(company_id))
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)
        return await self.plan_month_repo.list_by_company(company.id)
