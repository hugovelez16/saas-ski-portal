"""Caso de uso: vista previa sin persistir del importe actual frente al nuevo (R-TUR-20, R-TUR-21)."""

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException
from src.work_log.application.use_cases.compute_updated_values import compute_group_values, compute_updated_values
from src.work_log.application.use_cases.write_common import MSG_WORK_LOG_NOT_FOUND
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort


def _current_and_new(log: WorkLog, calc: dict | None) -> dict:
    curr_net = round(float(log.net_amount or 0.0), 2)
    curr_gross = round(float(log.gross_amount or 0.0), 2)
    curr_dur = round(float(log.duration or 0.0), 2)
    return {
        "work_log_id": log.id,
        "current_net_amount": curr_net,
        "current_gross_amount": curr_gross,
        "current_duration": curr_dur,
        "new_net_amount": round(float(calc["net_amount"]), 2) if calc is not None else curr_net,
        "new_gross_amount": round(float(calc["gross_amount"]), 2) if calc is not None else curr_gross,
        "new_duration": round(float(calc["duration"]), 2) if calc is not None else curr_dur,
    }


class PreviewWorkLogRecalculationUseCase:
    def __init__(
        self,
        *,
        work_log_repo: WorkLogRepositoryPort,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
    ):
        self.work_log_repo = work_log_repo
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo

    async def execute(
        self,
        *,
        work_log_id: str,
        company_id: str | None,
        changes: dict,
        apply_to_group: bool = False,
        recalculate_with_current_rates: bool = True,
    ) -> dict:
        """No escribe ni invalida la cache. Turno inexistente o de otra empresa: EntityNotFoundException."""
        scope = str(company_id) if company_id is not None else None
        log = await self.work_log_repo.get_in_company(str(work_log_id), scope)
        if log is None:
            raise EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)

        if apply_to_group and log.group_id:
            logs = await self.work_log_repo.list_group(log.company_id, log.group_id)
            computed = await compute_group_values(
                logs=logs,
                changes=changes,
                company_repo=self.company_repo,
                member_repo=self.member_repo,
                user_repo=self.user_repo,
                recalculate_with_current_rates=recalculate_with_current_rates,
            )
            totals = {"curr_net": 0.0, "curr_gross": 0.0, "new_net": 0.0, "new_gross": 0.0}
            primary_calc = None
            for item, _, calc in computed:
                c_net, c_gross = float(item.net_amount or 0.0), float(item.gross_amount or 0.0)
                totals["curr_net"] += c_net
                totals["curr_gross"] += c_gross
                totals["new_net"] += float(calc["net_amount"]) if calc is not None else c_net
                totals["new_gross"] += float(calc["gross_amount"]) if calc is not None else c_gross
                if str(item.id) == str(work_log_id):
                    primary_calc = calc
            return {
                **_current_and_new(log, primary_calc),
                "apply_to_group": True,
                "group_count": len(logs),
                "current_group_net_amount": round(totals["curr_net"], 2),
                "current_group_gross_amount": round(totals["curr_gross"], 2),
                "new_group_net_amount": round(totals["new_net"], 2),
                "new_group_gross_amount": round(totals["new_gross"], 2),
            }

        _, calc = await compute_updated_values(
            log=log,
            changes=changes,
            company_repo=self.company_repo,
            member_repo=self.member_repo,
            recalculate_with_current_rates=recalculate_with_current_rates,
        )
        return {**_current_and_new(log, calc), "apply_to_group": False, "group_count": 1}
