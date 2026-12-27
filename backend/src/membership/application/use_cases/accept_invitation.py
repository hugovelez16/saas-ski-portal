"""Caso de uso: aceptar una invitacion y crear o reactivar la membresia (R-MEM-07, R-MEM-23 a R-MEM-25)."""

from dataclasses import dataclass
from datetime import UTC, datetime

from access_policy import MSG_SUSPENDED
from audit import AuditAction

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import (
    DEFAULT_MEMBER_SORT_ORDER,
    MSG_COMPANY_NOT_FOUND,
    MemberDetail,
    member_snapshot,
)
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.invitation_common import (
    MSG_INVITATION_WRONG_EMAIL,
    validate_active_invitation,
)
from src.membership.application.use_cases.plan_limits import evaluate_member_addition, raise_monthly_peak
from src.membership.domain.entities.company_invitation import hash_invitation_token, normalize_invitation_email
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_invitation_repository_port import CompanyInvitationRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import (
    EntityNotFoundException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)


@dataclass(frozen=True)
class AcceptInvitationResult:
    company: Company
    detail: MemberDetail
    changed: bool


class AcceptInvitationUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        invitation_repo: CompanyInvitationRepositoryPort,
        audit_log: AuditLogPort,
        usage_repo: CompanyMonthlyUsageRepositoryPort | None = None,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.invitation_repo = invitation_repo
        self.audit_log = audit_log
        self.usage_repo = usage_repo

    async def execute(self, *, user_id: str, token: str) -> AcceptInvitationResult:
        """Valida el token y el correo de sesion, comprueba limites y crea/reactiva la membresia."""
        try:
            return await self._execute(user_id=user_id, token=token)
        finally:
            # Sin commit, el bloqueo duraria hasta cerrar la sesion y otra peticion detendria el event loop.
            await self.member_repo.release_locks()

    async def _execute(self, *, user_id: str, token: str) -> AcceptInvitationResult:
        now = datetime.now(UTC)
        token_hash = hash_invitation_token(token)
        invitation = await self.invitation_repo.get_by_token_hash(token_hash, for_update=True)
        invitation = validate_active_invitation(invitation, now=now)

        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise EntityNotFoundException("Usuario no encontrado")

        if normalize_invitation_email(user.email) != normalize_invitation_email(invitation.email):
            raise UnauthorizedDomainActionException(MSG_INVITATION_WRONG_EMAIL)

        if user.is_platform_admin:
            raise ValidationDomainException("Un administrador de plataforma no puede ser miembro de una empresa")

        company = await self.company_repo.get_by_id(invitation.company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)
        if not company.is_active:
            raise UnauthorizedDomainActionException(MSG_SUSPENDED)

        member = await self.member_repo.get_membership(user.id, company.id, for_update=True)
        invitation.accepted_at = now
        invitation.accepted_by_user_id = user.id

        if member is not None and member.is_active:
            await self.invitation_repo.save(invitation, commit=True)
            return AcceptInvitationResult(
                company=company,
                detail=MemberDetail(member=member, user=user),
                changed=False,
            )

        target_role = member.role if member is not None else CompanyRole.WORKER
        # Al aceptar solo aplican los topes duros: el sobrecoste de Verde/Azul se confirmo al invitar.
        check = await evaluate_member_addition(
            company,
            self.member_repo,
            target_role=target_role,
            soft_limits=False,
            usage_repo=self.usage_repo,
        )

        if member is None:
            member = CompanyMember(
                user_id=user.id,
                company_id=company.id,
                role=CompanyRole.WORKER,
                is_active=True,
                sort_order=DEFAULT_MEMBER_SORT_ORDER,
                # R-TAR-06: el alta copia el default de la empresa; reactivar no lo cambia
                is_gross=(company.settings or {}).get("default_is_gross") is True,
            )
            action, before = AuditAction.MEMBER_ADDED, None
        else:
            before = member_snapshot(member)
            member.is_active = True
            action = AuditAction.MEMBER_REACTIVATED

        await self.audit_log.record(
            action=action,
            actor_id=user.id,
            company_id=company.id,
            target_user_id=user.id,
            old_value=before,
            new_value=member_snapshot(member),
            reason="invitation",
            extra={"invitation_id": invitation.id},
        )
        await self.invitation_repo.save(invitation, commit=False)
        await raise_monthly_peak(self.usage_repo, company.id, check)
        saved_member = await self.member_repo.save(member)
        return AcceptInvitationResult(
            company=company,
            detail=MemberDetail(member=saved_member, user=user),
            changed=True,
        )
