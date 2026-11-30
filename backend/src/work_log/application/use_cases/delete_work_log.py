"""Caso de uso: borrado de un turno de la empresa indicada (R-TUR-05)."""

from src.shared.domain.domain_exceptions import EntityNotFoundException
from src.work_log.application.use_cases.write_common import MSG_WORK_LOG_NOT_FOUND
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort


class DeleteWorkLogUseCase:
    def __init__(self, *, work_log_repo: WorkLogRepositoryPort, cache: DashboardCachePort):
        self.work_log_repo = work_log_repo
        self.cache = cache

    async def execute(self, *, work_log_id: str, company_id: str | None) -> None:
        """Un turno inexistente o de otra empresa lanza EntityNotFoundException. `company_id` None solo borra turnos
        sin empresa (la autorizacion previa es del router)."""
        scope = str(company_id) if company_id is not None else None
        if not await self.work_log_repo.delete_in_company(str(work_log_id), scope):
            raise EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)
        if scope:
            self.cache.invalidate_company(scope)
