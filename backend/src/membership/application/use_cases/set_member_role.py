"""Caso de uso: cambio de rol de una membresia (solo PA; lo decide el router). No hay guardia de ultimo manager (E7)."""

from typing import Optional

from audit import AuditAction

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import MSG_MEMBER_NOT_FOUND, MemberDetail
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.plan_limits import (
    evaluate_member_addition,
    raise_monthly_peak,
    record_over_limit,
)
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException

ASSIGNABLE_ROLES = (CompanyRole.WORKER.value, CompanyRole.MANAGER.value)


class SetMemberRoleUseCase:
    def __init__(
        self,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        audit_log: AuditLogPort,
        company_repo: Optional[CompanyRepositoryPort] = None,
        usage_repo: Optional[CompanyMonthlyUsageRepositoryPort] = None,
    ):
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.audit_log = audit_log
        self.company_repo = company_repo
        self.usage_repo = usage_repo

    async def execute(
        self,
        *,
        actor_id: str,
        company_id: str,
        user_id: str,
        role: str,
        confirm_over_limit: bool = False,
    ) -> MemberDetail:
        """El rol `admin` de membresia esta reservado y no se puede asignar. Mismo rol: sin cambios ni evento."""
        if role not in ASSIGNABLE_ROLES:
            raise ValidationDomainException("Rol no permitido: usa worker o manager")
        member = await self.member_repo.get_membership(user_id, company_id)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)
        user = await self.user_repo.get_by_id(user_id)

        old_role = member.role.value
        if old_role == role:
            return MemberDetail(member=member, user=user)

        new_role = CompanyRole(role)
        check = None
        if member.is_active and self.company_repo is not None:
            company = await self.company_repo.get_by_id(company_id)
            if company is not None:
                check = await evaluate_member_addition(
                    company,
                    self.member_repo,
                    target_role=new_role,
                    confirm_over_limit=confirm_over_limit,
                    usage_repo=self.usage_repo,
                    replaces_role=member.role,
                )

        member.role = new_role
        await self.audit_log.record(
            action=AuditAction.MEMBER_ROLE_CHANGED,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=user_id,
            old_value={"role": old_role},
            new_value={"role": role},
        )
        if check is not None:
            await record_over_limit(
                self.audit_log,
                check,
                actor_id=actor_id,
                company_id=company_id,
                target_user_id=user_id,
                reason="role_change",
            )
            await raise_monthly_peak(self.usage_repo, company_id, check)
        return MemberDetail(member=await self.member_repo.save(member), user=user)
