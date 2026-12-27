"""Caso de uso: edicion de un turno, o de todo su grupo (R-TUR-05, R-TUR-06, R-TUR-17 a R-TUR-20)."""

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException
from src.work_log.application.use_cases.compute_updated_values import compute_group_values, compute_updated_values
from src.work_log.application.use_cases.write_common import (
    MSG_WORK_LOG_NOT_FOUND,
    WorkLogWriteResult,
    apply_update,
    missing_extra_warnings,
    overlap_warnings,
)
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort


class UpdateWorkLogUseCase:
    def __init__(
        self,
        *,
        work_log_repo: WorkLogRepositoryPort,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        cache: DashboardCachePort,
    ):
        self.work_log_repo = work_log_repo
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.cache = cache

    async def execute(
        self,
        *,
        work_log_id: str,
        company_id: str | None,
        changes: dict,
        apply_to_group: bool = False,
        recalculate_with_current_rates: bool = False,
    ) -> WorkLogWriteResult:
        """`changes` es `model_dump(exclude_unset=True)`. Solo toca turnos de `company_id`."""
        scope = str(company_id) if company_id is not None else None
        # Los bloqueos (#591) se liberan en cualquier salida; tras el commit de update_many no tienen efecto
        try:
            # Lectura sin bloqueo solo para conocer el grupo; los importes se calculan sobre lo leido con bloqueo
            actual = await self.work_log_repo.get_in_company(str(work_log_id), scope)
            if actual is None:
                raise EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)

            if apply_to_group and actual.group_id:
                # Turnos del mismo grupo Y de la misma empresa, bloqueados en orden de id
                logs = await self.work_log_repo.list_group(actual.company_id, actual.group_id, for_update=True)
                if not any(str(item.id) == str(work_log_id) for item in logs):
                    raise EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)
                # Ninguno se confirma hasta que todos se han calculado
                computed = await compute_group_values(
                    logs=logs,
                    changes=changes,
                    company_repo=self.company_repo,
                    member_repo=self.member_repo,
                    user_repo=self.user_repo,
                    recalculate_with_current_rates=recalculate_with_current_rates,
                )
                for item, new_data, calc in computed:
                    apply_update(item, new_data, calc)
                saved = await self.work_log_repo.update_many(logs)
                primary = next((s for s in saved if str(s.id) == str(work_log_id)), None) or (
                    saved[0] if saved else None
                )
            else:
                log = await self.work_log_repo.get_in_company(str(work_log_id), scope, for_update=True)
                if log is None:
                    raise EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)
                new_data, calc = await compute_updated_values(
                    log=log,
                    changes=changes,
                    company_repo=self.company_repo,
                    member_repo=self.member_repo,
                    recalculate_with_current_rates=recalculate_with_current_rates,
                )
                apply_update(log, new_data, calc)
                primary = await self.work_log_repo.update(log)
        finally:
            await self.work_log_repo.release_locks()

        if scope:
            self.cache.invalidate_company(scope)
        return WorkLogWriteResult(
            primary, await overlap_warnings(self.work_log_repo, primary) + missing_extra_warnings(primary)
        )
