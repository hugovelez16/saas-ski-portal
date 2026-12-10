"""Caso de uso: informe de uso de todas las empresas en un mes (issue #281, R-MOD-23, R-EMP-45, R-EMP-49).

Solo lo invoca el PA (la guarda la pone el router). Una fila por empresa, ordenadas por nombre. Los picos y el
estado del mes (`month_active`) se leen en bloque por mes; el recuento de miembros activos solo corre en el mes
en curso, igual que en el panel de la empresa.
"""

from dataclasses import dataclass
from datetime import date

from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.application.use_cases.usage_common import plan_kind_of, plan_of, resolve_peaks
from src.module.domain.entities.company_usage_panel import PlanKind
from src.module.domain.plan_pricing import current_month
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.module.domain.ports.company_plan_month_repository_port import CompanyPlanMonthRepositoryPort

PAGE_SIZE = 100


@dataclass(frozen=True)
class UsageReportRow:
    company_id: str
    company_name: str
    plan: str | None
    plan_kind: PlanKind
    month_active: bool | None  # None si la empresa no tiene fila de mes del plan
    peak_monitors: int | None
    peak_managers: int | None


class GetUsageReportUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        usage_repo: CompanyMonthlyUsageRepositoryPort,
        plan_month_repo: CompanyPlanMonthRepositoryPort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.usage_repo = usage_repo
        self.plan_month_repo = plan_month_repo

    async def execute(self, month: date | None = None) -> tuple[date, list[UsageReportRow]]:
        """Mes normalizado al dia 1 y filas de todas las empresas ordenadas por nombre."""
        target = (month or current_month()).replace(day=1)
        usage_by_company = {str(row.company_id): row for row in await self.usage_repo.list_by_month(target)}
        plan_month_by_company = {str(row.company_id): row for row in await self.plan_month_repo.list_by_month(target)}

        rows: list[UsageReportRow] = []
        for company in await self._all_companies():
            company_key = str(company.id)
            peak_monitors, peak_managers = await resolve_peaks(
                self.member_repo, company.id, target, usage_by_company.get(company_key)
            )
            plan_month = plan_month_by_company.get(company_key)
            plan = plan_of(company)
            rows.append(
                UsageReportRow(
                    company_id=company_key,
                    company_name=company.name,
                    plan=plan,
                    plan_kind=plan_kind_of(plan),
                    month_active=plan_month.is_active if plan_month is not None else None,
                    peak_monitors=peak_monitors,
                    peak_managers=peak_managers,
                )
            )
        rows.sort(key=lambda row: row.company_name.casefold())
        return target, rows

    async def _all_companies(self) -> list[Company]:
        """Recorre todas las empresas por paginas de `PAGE_SIZE` hasta agotarlas."""
        companies: list[Company] = []
        skip = 0
        while True:
            batch = await self.company_repo.list_companies(skip=skip, limit=PAGE_SIZE)
            companies.extend(batch)
            if len(batch) < PAGE_SIZE:
                return companies
            skip += PAGE_SIZE
