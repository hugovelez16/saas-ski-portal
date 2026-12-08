"""Caso de uso: marcar un mes del plan de una empresa como activo o inactivo (issue #279).

Reglas: el mes se guarda siempre el dia 1; repetir el valor que ya hay no escribe ni audita (R-AUD-01 solo
registra cambios reales); la auditoria `company.plan_months_changed` se anade antes del `save`, que confirma
el cambio y su entrada en la misma transaccion.
"""

from datetime import date
from typing import Any

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.application.use_cases.common import MSG_COMPANY_NOT_FOUND, utc_now
from src.module.domain.entities.company_plan_month import CompanyPlanMonth
from src.module.domain.ports.company_plan_month_repository_port import CompanyPlanMonthRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class SetCompanyPlanMonthUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        plan_month_repo: CompanyPlanMonthRepositoryPort,
        audit_log: AuditLogPort,
    ):
        self.company_repo = company_repo
        self.plan_month_repo = plan_month_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: Any, company_id: Any, month: date, is_active: bool) -> CompanyPlanMonth:
        company = await self.company_repo.get_by_id(str(company_id))
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        month_start = month.replace(day=1)
        current = await self.plan_month_repo.get(company.id, month_start)
        if current is not None and current.is_active == is_active:
            return current

        old_is_active = current.is_active if current is not None else None
        await self.audit_log.record(
            action=AuditAction.COMPANY_PLAN_MONTHS_CHANGED,
            actor_id=actor_id,
            company_id=company.id,
            old_value={"month": month_start.isoformat(), "is_active": old_is_active},
            new_value={"month": month_start.isoformat(), "is_active": is_active},
        )
        if current is None:
            current = CompanyPlanMonth(company_id=company.id, month=month_start, is_active=is_active)
        else:
            current.is_active = is_active
        current.updated_at = utc_now()
        return await self.plan_month_repo.save(current)
