"""Fabricas del repositorio de consulta y de los casos de uso de lectura de turnos (#232)."""

from database import get_db
from fastapi import Depends
from src.work_log.application.use_cases.get_billing_summary import GetBillingSummaryUseCase
from src.work_log.application.use_cases.get_daily_report import GetDailyReportUseCase
from src.work_log.application.use_cases.get_dashboard_summary import GetDashboardSummaryUseCase
from src.work_log.application.use_cases.get_work_log_report import GetWorkLogReportUseCase
from src.work_log.application.use_cases.get_work_log_summary import GetWorkLogSummaryUseCase
from src.work_log.application.use_cases.list_work_logs import ListWorkLogsUseCase
from src.work_log.infrastructure.dashboard_query_repository import SqlAlchemyDashboardQueryRepository
from src.work_log.infrastructure.work_log_query_repository import SqlAlchemyWorkLogQueryRepository

from routers.v2 import work_log_deps as wl_deps


def get_work_log_query_repository(db=Depends(get_db)) -> SqlAlchemyWorkLogQueryRepository:
    return SqlAlchemyWorkLogQueryRepository(db)


def get_dashboard_query_repository(db=Depends(get_db)) -> SqlAlchemyDashboardQueryRepository:
    return SqlAlchemyDashboardQueryRepository(db)


def get_dashboard_summary_use_case(
    query=Depends(get_dashboard_query_repository), cache=Depends(wl_deps.get_dashboard_cache)
) -> GetDashboardSummaryUseCase:
    return GetDashboardSummaryUseCase(query, cache)


def get_list_work_logs_use_case(query=Depends(get_work_log_query_repository)) -> ListWorkLogsUseCase:
    return ListWorkLogsUseCase(query)


def get_work_log_summary_use_case(
    query=Depends(get_work_log_query_repository), cache=Depends(wl_deps.get_dashboard_cache)
) -> GetWorkLogSummaryUseCase:
    return GetWorkLogSummaryUseCase(query, cache)


def get_work_log_report_use_case(
    query=Depends(get_work_log_query_repository),
    summary_use_case=Depends(get_work_log_summary_use_case),
) -> GetWorkLogReportUseCase:
    return GetWorkLogReportUseCase(query, summary_use_case)


def get_billing_summary_use_case(query=Depends(get_work_log_query_repository)) -> GetBillingSummaryUseCase:
    return GetBillingSummaryUseCase(query)


def get_daily_report_use_case(query=Depends(get_work_log_query_repository)) -> GetDailyReportUseCase:
    return GetDailyReportUseCase(query)
