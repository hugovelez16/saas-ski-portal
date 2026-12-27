"""Caso de uso: alta masiva de turnos para varios usuarios con el mismo group_id (R-TUR-03, R-TUR-07)."""

import uuid

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import InactiveMembershipException
from src.work_log.application.use_cases.write_common import (
    MSG_NO_ACTIVE_MEMBERSHIP,
    WorkLogWriteResult,
    adjust_end_date_for_midnight,
    drop_calculated_keys,
    missing_extra_warnings,
    overlap_warnings,
    owner_name,
    rate_is_missing,
)
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.errors import MissingRateError
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log, resolve_worklog_type_def


class CreateWorkLogBulkUseCase:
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
        """Crea un turno por usuario, todo o nada. Devuelve el primero con los avisos de todo el lote."""
        group_id = str(uuid.uuid4())
        company_id = str(data["company_id"])
        company = await self.company_repo.get_by_id(company_id)
        tax_config = company.tax_config if company else None
        defs = company.worklog_definitions or {} if company else {}

        # Todo o nada: se comprueba a todos los usuarios antes de crear ningun turno (R-TUR-03)
        members = {}
        user_ids = list(dict.fromkeys(str(u) for u in data["user_ids"]))  # un turno por usuario
        for user_id in user_ids:
            member = await self.member_repo.get_active_membership(user_id, company_id)
            if member is None:
                raise InactiveMembershipException(MSG_NO_ACTIVE_MEMBERSHIP)
            members[user_id] = member

        work_type = data["type"].value if hasattr(data["type"], "value") else data["type"]
        type_def = resolve_worklog_type_def(defs, work_type)

        logs = []
        for user_id in user_ids:
            member = members[user_id]
            type_rate = (member.rates_config or {}).get(work_type, {})
            if rate_is_missing(type_rate):
                name = await owner_name(self.user_repo, user_id)
                raise MissingRateError(
                    f"El usuario {name} no tiene un precio (rate) configurado para el tipo '{work_type}'."
                )

            individual = dict(data)
            individual.pop("user_ids", None)
            individual.pop("group_id", None)
            individual["user_id"] = user_id
            adjust_end_date_for_midnight(individual, type_def)

            calc = calculate_work_log(individual, type_def, type_rate, tax_config, is_gross=bool(member.is_gross))
            drop_calculated_keys(individual)

            # group_id no es una columna: vive en extra_data y lo genera siempre el backend
            extra_data = dict(individual.get("extra_data") or {})
            extra_data["group_id"] = group_id
            logs.append(
                WorkLog(
                    user_id=user_id,
                    company_id=company_id,
                    type=work_type,
                    start_date=individual["start_date"],
                    end_date=individual["end_date"],
                    start_time=individual.get("start_time"),
                    end_time=individual.get("end_time"),
                    description=individual.get("description"),
                    extra_data=extra_data,
                    net_amount=calc["net_amount"],
                    gross_amount=calc["gross_amount"],
                    duration=calc["duration"],
                    calculation_snapshot=calc["snapshot"],
                )
            )

        created = await self.work_log_repo.add_many(logs)
        self.cache.invalidate_company(company_id)
        warnings = []
        for log in created:
            warnings.extend(await overlap_warnings(self.work_log_repo, log, with_user_id=True))
            warnings.extend(missing_extra_warnings(log, with_user_id=True))
        return WorkLogWriteResult(created[0], warnings)
