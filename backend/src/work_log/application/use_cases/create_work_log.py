"""Caso de uso: alta de un turno con el motor de calculo dinamico (R-TUR-01, R-TUR-03, R-TUR-13, R-TUR-14)."""

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import InactiveMembershipException
from src.work_log.application.use_cases.write_common import (
    MSG_NO_ACTIVE_MEMBERSHIP,
    WorkLogWriteResult,
    adjust_end_date_for_midnight,
    drop_calculated_keys,
    ensure_rate,
    missing_extra_warnings,
    overlap_warnings,
)
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log, resolve_worklog_type_def


class CreateWorkLogUseCase:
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

    async def execute(self, *, data: dict) -> WorkLogWriteResult:
        """`data` lleva las claves de `WorkLogCreate.model_dump()`. Las autorizaciones las resuelve el router."""
        company_id = str(data["company_id"])
        user_id = str(data["user_id"])

        company = await self.company_repo.get_by_id(company_id)
        member = await self.member_repo.get_active_membership(user_id, company_id)
        if not company or not member:
            # Defensa en profundidad: el router ya exige membresia activa (R-TUR-03)
            raise InactiveMembershipException(MSG_NO_ACTIVE_MEMBERSHIP)
        defs = company.worklog_definitions or {}
        rates = member.rates_config or {}

        # Definicion del tipo y tarifa (R-TUR-13, R-TUR-14)
        work_type = data["type"].value if hasattr(data["type"], "value") else data["type"]
        type_def = resolve_worklog_type_def(defs, work_type)
        type_rate = rates.get(work_type, {})
        ensure_rate(
            type_rate, f"No se ha encontrado un precio (rate) configurado para el tipo '{work_type}' para este usuario."
        )

        work_log_data = dict(data)
        work_log_data.pop("group_id", None)
        adjust_end_date_for_midnight(work_log_data, type_def)

        calc = calculate_work_log(work_log_data, type_def, type_rate, company.tax_config, is_gross=bool(member.is_gross))
        drop_calculated_keys(work_log_data)

        # El grupo solo lo genera el backend (bulk): se descarta un group_id colado en extra_data
        extra_data = dict(work_log_data.get("extra_data") or {})
        extra_data.pop("group_id", None)

        log = WorkLog(
            user_id=user_id,
            company_id=company_id,
            type=work_type,
            start_date=work_log_data["start_date"],
            end_date=work_log_data["end_date"],
            start_time=work_log_data.get("start_time"),
            end_time=work_log_data.get("end_time"),
            description=work_log_data.get("description"),
            extra_data=extra_data,
            net_amount=calc["net_amount"],
            gross_amount=calc["gross_amount"],
            duration=calc["duration"],
            calculation_snapshot=calc["snapshot"],
        )
        saved = await self.work_log_repo.add(log)
        self.cache.invalidate_company(company_id)
        return WorkLogWriteResult(
            saved, await overlap_warnings(self.work_log_repo, saved) + missing_extra_warnings(saved)
        )
