"""Caso de uso: crear o renovar una invitacion por correo (R-MEM-07, R-MEM-23 a R-MEM-25)."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Optional

from audit import AuditAction

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import MSG_COMPANY_NOT_FOUND
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.invitation_common import (
    EmailSenderFn,
    InvitationEmailDeliveryError,
    InvitationView,
    default_email_sender,
    resolve_inviter_name,
)
from src.membership.application.use_cases.plan_limits import evaluate_member_addition, record_over_limit
from src.membership.domain.entities.company_invitation import (
    CompanyInvitation,
    generate_invitation_token,
    normalize_invitation_email,
)
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_invitation_repository_port import CompanyInvitationRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CreateInvitationResult:
    view: InvitationView
    created: bool


class CreateInvitationUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        invitation_repo: CompanyInvitationRepositoryPort,
        audit_log: AuditLogPort,
        email_sender: Optional[EmailSenderFn] = None,
        usage_repo: Optional[CompanyMonthlyUsageRepositoryPort] = None,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.invitation_repo = invitation_repo
        self.audit_log = audit_log
        self.email_sender = email_sender or default_email_sender
        self.usage_repo = usage_repo

    async def execute(
        self, *, actor_id: str, company_id: str, email: str, confirm_over_limit: bool = False
    ) -> CreateInvitationResult:
        """Crea o renueva una invitacion de 7 dias y envia correo; respuesta neutra exista o no la cuenta."""
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        normalized_email = normalize_invitation_email(email)
        now = datetime.now(UTC)
        # Las pendientes entran en el coste de Verde/Azul, pero no ocupan plaza ni suben el pico (R-MOD-23)
        pending = await self.invitation_repo.count_pending_by_company(
            company_id, now=now, exclude_email=normalized_email
        )
        check = await evaluate_member_addition(
            company,
            self.member_repo,
            target_role=CompanyRole.WORKER,
            confirm_over_limit=confirm_over_limit,
            pending_invitations=pending,
            usage_repo=self.usage_repo,
        )

        actor = await self.user_repo.get_by_id(actor_id)
        inviter_name = resolve_inviter_name(actor)

        raw_token, token_hash = generate_invitation_token()
        expires_at = CompanyInvitation.default_expires_at(now)

        existing = await self.invitation_repo.get_pending_by_company_and_email(company_id, normalized_email)
        if existing is not None:
            existing.token_hash = token_hash
            existing.invited_by_user_id = actor_id
            existing.expires_at = expires_at
            invitation = existing
            created = False
        else:
            invitation = CompanyInvitation(
                company_id=company_id,
                email=normalized_email,
                token_hash=token_hash,
                invited_by_user_id=actor_id,
                expires_at=expires_at,
            )
            created = True

        saved = await self.invitation_repo.save(invitation, commit=False)
        await self.audit_log.record(
            action=AuditAction.MEMBER_INVITED,
            actor_id=actor_id,
            company_id=company_id,
            new_value={
                "invitation_id": saved.id,
                "email": normalized_email,
                "expires_at": expires_at.isoformat(),
            },
        )
        if check.over_limit is not None:
            invitee = await self.user_repo.get_by_email(normalized_email)
            await record_over_limit(
                self.audit_log,
                check,
                actor_id=actor_id,
                company_id=company_id,
                target_user_id=invitee.id if invitee is not None else None,
                reason="invitation",
            )
        try:
            await self.email_sender(
                email=normalized_email,
                company_name=company.name,
                inviter_name=inviter_name,
                token=raw_token,
            )
        except Exception as exc:
            await self.invitation_repo.rollback()
            logger.warning("Error enviando correo de invitacion %s para empresa %s", saved.id, company_id)
            raise InvitationEmailDeliveryError("No se pudo enviar el correo de invitacion") from exc

        await self.invitation_repo.commit()
        return CreateInvitationResult(view=InvitationView(invitation=saved, invited_by_name=inviter_name), created=created)
