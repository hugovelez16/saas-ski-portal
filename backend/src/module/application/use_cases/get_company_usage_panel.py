"""Caso de uso: panel de consumo de una empresa en un mes (issue #281, R-MOD-22, R-MOD-23, R-MOD-26).

La autorizacion la decide el router (`require_company(ROLE_MANAGER)`); este caso de uso solo calcula. `month` None
es el mes en curso (Europe/Madrid) y cualquier fecha se normaliza al dia 1.
"""

from datetime import date

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.application.use_cases.common import MSG_COMPANY_NOT_FOUND
from src.module.application.use_cases.usage_common import build_panel, plan_of, resolve_peaks
from src.module.domain.entities.company_usage_panel import CompanyUsagePanel
from src.module.domain.plan_pricing import current_month
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class GetCompanyUsagePanelUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        usage_repo: CompanyMonthlyUsageRepositoryPort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.usage_repo = usage_repo

    async def execute(self, company_id, month: date | None = None) -> CompanyUsagePanel:
        """Panel del mes de la empresa; empresa inexistente lanza 404."""
        company = await self.company_repo.get_by_id(str(company_id))
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        target = (month or current_month()).replace(day=1)
        stored = await self.usage_repo.get(company.id, target)
        peak_monitors, peak_managers = await resolve_peaks(self.member_repo, company.id, target, stored)
        return build_panel(target, plan_of(company), peak_monitors, peak_managers)
