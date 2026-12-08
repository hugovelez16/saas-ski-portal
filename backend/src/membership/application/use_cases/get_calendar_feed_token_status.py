"""Caso de uso: estado del token del feed iCal de la propia membresia, sin devolver token ni hash (issue #128)."""

from dataclasses import dataclass
from datetime import datetime

from src.membership.domain.ports.calendar_feed_token_repository_port import CalendarFeedTokenRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import InactiveMembershipException


@dataclass(frozen=True)
class CalendarFeedTokenStatus:
    active: bool
    created_at: datetime | None


class GetCalendarFeedTokenStatusUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort, token_repo: CalendarFeedTokenRepositoryPort):
        self.member_repo = member_repo
        self.token_repo = token_repo

    async def execute(self, *, user_id: str, company_id: str) -> CalendarFeedTokenStatus:
        membership = await self.member_repo.get_active_membership(user_id, company_id)
        if (
            membership is None
            or not membership.is_active
            or membership.user_id != user_id
            or membership.company_id != company_id
        ):
            raise InactiveMembershipException("Sin membresia activa en la empresa")

        token = await self.token_repo.get(user_id, company_id)
        if token is None:
            return CalendarFeedTokenStatus(active=False, created_at=None)
        return CalendarFeedTokenStatus(active=True, created_at=token.created_at)
