"""Caso de uso: alta directa de un usuario en una empresa por email (solo PA; lo decide el router)."""

from dataclasses import dataclass

from audit import AuditAction

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import (
    DEFAULT_MEMBER_SORT_ORDER,
    MSG_COMPANY_NOT_FOUND,
    MSG_USER_EMAIL_NOT_FOUND,
    MemberDetail,
    member_snapshot,
)
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.plan_limits import (
    evaluate_member_addition,
    raise_monthly_peak,
    record_over_limit,
)
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException


@dataclass(frozen=True)
class AddMemberResult:
    detail: MemberDetail
    created: bool


class AddMemberUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        audit_log: AuditLogPort,
        usage_repo: CompanyMonthlyUsageRepositoryPort | None = None,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.audit_log = audit_log
        self.usage_repo = usage_repo

    async def execute(
        self, *, actor_id: str, company_id: str, email: str, confirm_over_limit: bool = False
    ) -> AddMemberResult:
        """Miembro nuevo: `worker` activo. Inactivo: se reactiva conservando su rol previo (R-MEM-12). Activo: sin cambios."""
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)
        user = await self.user_repo.get_by_email(email)
        if user is None:
            raise EntityNotFoundException(MSG_USER_EMAIL_NOT_FOUND)
        if user.is_platform_admin:
            raise ValidationDomainException("Un administrador de plataforma no puede ser miembro de una empresa")

        member = await self.member_repo.get_membership(user.id, company_id)
        if member is not None and member.is_active:
            return AddMemberResult(MemberDetail(member=member, user=user), created=False)

        target_role = member.role if member is not None else CompanyRole.WORKER
        check = await evaluate_member_addition(
            company,
            self.member_repo,
            target_role=target_role,
            confirm_over_limit=confirm_over_limit,
            usage_repo=self.usage_repo,
        )

        if member is None:
            member = CompanyMember(
                user_id=user.id,
                company_id=company_id,
                role=CompanyRole.WORKER,
                is_active=True,
                sort_order=DEFAULT_MEMBER_SORT_ORDER,
                # R-TAR-06: el alta copia el default de la empresa; reactivar no lo cambia
                is_gross=(company.settings or {}).get("default_is_gross") is True,
            )
            action, before, created = AuditAction.MEMBER_ADDED, None, True
        else:
            before = member_snapshot(member)
            member.is_active = True
            action, created = AuditAction.MEMBER_REACTIVATED, False

        # La auditoria va antes de save: el commit del repositorio confirma ambas a la vez.
        await self.audit_log.record(
            action=action,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=user.id,
            old_value=before,
            new_value=member_snapshot(member),
        )
        await record_over_limit(
            self.audit_log,
            check,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=user.id,
            reason="add" if created else "reactivation",
        )
        await raise_monthly_peak(self.usage_repo, company_id, check)
        saved = await self.member_repo.save(member)
        return AddMemberResult(MemberDetail(member=saved, user=user), created=created)
