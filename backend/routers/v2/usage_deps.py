"""Fabricas de los casos de uso del panel de consumo y del informe de uso (#281, R-MOD-22, R-MOD-23)."""

from database import get_db
from fastapi import Depends
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.module.application.use_cases.get_company_usage_panel import GetCompanyUsagePanelUseCase
from src.module.application.use_cases.get_usage_report import GetUsageReportUseCase
from src.module.infrastructure.company_monthly_usage_repository import SqlAlchemyCompanyMonthlyUsageRepository
from src.module.infrastructure.company_plan_month_repository import SqlAlchemyCompanyPlanMonthRepository


def get_company_usage_panel_use_case(
    db=Depends(get_db),
) -> GetCompanyUsagePanelUseCase:
    return GetCompanyUsagePanelUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def get_usage_report_use_case(db=Depends(get_db)) -> GetUsageReportUseCase:
    return GetUsageReportUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyCompanyMonthlyUsageRepository(db),
        SqlAlchemyCompanyPlanMonthRepository(db),
    )
