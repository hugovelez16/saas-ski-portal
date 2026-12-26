"""Fabricas de repositorios, cache y casos de uso de escritura de turnos (#231)."""

from database import get_db
from fastapi import Depends
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.application.use_cases.create_work_log_bulk import CreateWorkLogBulkUseCase
from src.work_log.application.use_cases.delete_work_log import DeleteWorkLogUseCase
from src.work_log.application.use_cases.preview_work_log_recalculation import PreviewWorkLogRecalculationUseCase
from src.work_log.application.use_cases.recalculate_missing_extras import RecalculateMissingExtrasUseCase
from src.work_log.application.use_cases.update_work_log import UpdateWorkLogUseCase
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository


def get_work_log_repository(db=Depends(get_db)) -> SqlAlchemyWorkLogRepository:
    return SqlAlchemyWorkLogRepository(db)


def get_dashboard_cache() -> RedisDashboardCache:
    return RedisDashboardCache()


def _write_dependencies(db) -> dict:
    return {
        "work_log_repo": SqlAlchemyWorkLogRepository(db),
        "company_repo": SqlAlchemyCompanyRepository(db),
        "member_repo": SqlAlchemyCompanyMemberRepository(db),
        "user_repo": SqlAlchemyUserRepository(db),
    }


def get_create_work_log_use_case(db=Depends(get_db), cache=Depends(get_dashboard_cache)) -> CreateWorkLogUseCase:
    return CreateWorkLogUseCase(**_write_dependencies(db), cache=cache)


def get_create_work_log_bulk_use_case(
    db=Depends(get_db), cache=Depends(get_dashboard_cache)
) -> CreateWorkLogBulkUseCase:
    return CreateWorkLogBulkUseCase(**_write_dependencies(db), cache=cache)


def get_update_work_log_use_case(db=Depends(get_db), cache=Depends(get_dashboard_cache)) -> UpdateWorkLogUseCase:
    return UpdateWorkLogUseCase(**_write_dependencies(db), cache=cache)


def get_preview_work_log_recalculation_use_case(db=Depends(get_db)) -> PreviewWorkLogRecalculationUseCase:
    return PreviewWorkLogRecalculationUseCase(**_write_dependencies(db))


def get_recalculate_missing_extras_use_case(
    db=Depends(get_db), cache=Depends(get_dashboard_cache)
) -> RecalculateMissingExtrasUseCase:
    return RecalculateMissingExtrasUseCase(
        SqlAlchemyWorkLogRepository(db),
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyAuditLog(db),
        cache,
    )


def get_delete_work_log_use_case(
    work_log_repo=Depends(get_work_log_repository), cache=Depends(get_dashboard_cache)
) -> DeleteWorkLogUseCase:
    return DeleteWorkLogUseCase(work_log_repo=work_log_repo, cache=cache)
