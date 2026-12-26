"""Dependencias de v2 para reportes de soporte (separado de `deps.py` por limite ADR-0007)."""

from typing import Any

from database import get_db
from fastapi import BackgroundTasks, Depends
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.support.application.use_cases.create_support_report import CreateSupportReportUseCase
from src.support.application.use_cases.get_support_report import GetSupportReportUseCase
from src.support.application.use_cases.list_support_reports import ListSupportReportsUseCase
from src.support.application.use_cases.update_support_report_status import UpdateSupportReportStatusUseCase
from src.support.infrastructure.platform_support_notifier import PlatformSupportNotifier
from src.support.infrastructure.support_rate_limiter import RedisSupportRateLimiter
from src.support.infrastructure.support_report_repository import SqlAlchemySupportReportRepository

from routers.v2.push_deps import get_enqueue_platform_admin_notification_use_case


def get_support_notifier(
    background_tasks: BackgroundTasks,
    db: Any = Depends(get_db),
) -> PlatformSupportNotifier:
    return PlatformSupportNotifier(
        db,
        get_enqueue_platform_admin_notification_use_case(background_tasks, db),
        background_tasks,
    )


def get_support_rate_limiter() -> RedisSupportRateLimiter:
    return RedisSupportRateLimiter(limit=5, window_seconds=3600)


def get_support_report_repository(db: Any = Depends(get_db)) -> SqlAlchemySupportReportRepository:
    return SqlAlchemySupportReportRepository(db)


def get_create_support_report_use_case(
    repository=Depends(get_support_report_repository),
    notifier=Depends(get_support_notifier),
    rate_limiter=Depends(get_support_rate_limiter),
) -> CreateSupportReportUseCase:
    return CreateSupportReportUseCase(repository, notifier, rate_limiter)


def get_list_support_reports_use_case(
    repository=Depends(get_support_report_repository),
) -> ListSupportReportsUseCase:
    return ListSupportReportsUseCase(repository)


def get_get_support_report_use_case(
    repository=Depends(get_support_report_repository),
) -> GetSupportReportUseCase:
    return GetSupportReportUseCase(repository)


def get_update_support_report_status_use_case(
    db: Any = Depends(get_db),
    repository=Depends(get_support_report_repository),
) -> UpdateSupportReportStatusUseCase:
    return UpdateSupportReportStatusUseCase(repository, SqlAlchemyAuditLog(db))
