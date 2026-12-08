"""Caso de uso: crear o regenerar el token del feed iCal de la propia membresia (issue #128)."""

from dataclasses import dataclass
from datetime import UTC, datetime

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.membership.domain.entities.calendar_feed_token import CalendarFeedToken, generate_calendar_feed_token
from src.membership.domain.ports.calendar_feed_token_repository_port import CalendarFeedTokenRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import InactiveMembershipException


@dataclass(frozen=True)
class CalendarFeedTokenCreated:
    token: str
    created_at: datetime


class CreateCalendarFeedTokenUseCase:
    def __init__(
        self,
        member_repo: CompanyMemberRepositoryPort,
        token_repo: CalendarFeedTokenRepositoryPort,
        audit: AuditLogPort,
    ):
        self.member_repo = member_repo
        self.token_repo = token_repo
        self.audit = audit

    async def execute(self, *, user_id: str, company_id: str) -> CalendarFeedTokenCreated:
        """Crea el token, o lo regenera si ya existia (el hash anterior deja de valer)."""
        membership = await self.member_repo.get_active_membership(user_id, company_id)
        if (
            membership is None
            or not membership.is_active
            or membership.user_id != user_id
            or membership.company_id != company_id
        ):
            raise InactiveMembershipException("Sin membresia activa en la empresa")

        regenerated = await self.token_repo.get(user_id, company_id) is not None
        raw_token, token_hash = generate_calendar_feed_token()
        created_at = datetime.now(UTC)
        await self.token_repo.save(
            CalendarFeedToken(user_id=user_id, company_id=company_id, token_hash=token_hash, created_at=created_at)
        )
        await self.audit.record(
            action=AuditAction.CALENDAR_FEED_TOKEN_CREATED,
            actor_id=user_id,
            company_id=company_id,
            target_user_id=user_id,
            new_value={"regenerated": regenerated},
        )
        await self.token_repo.commit()
        return CalendarFeedTokenCreated(token=raw_token, created_at=created_at)
