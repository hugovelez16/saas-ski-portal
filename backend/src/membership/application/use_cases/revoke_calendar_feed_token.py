"""Caso de uso: revocar el token del feed iCal de la propia membresia (issue #128)."""

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.membership.domain.ports.calendar_feed_token_repository_port import CalendarFeedTokenRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, InactiveMembershipException


class RevokeCalendarFeedTokenUseCase:
    def __init__(
        self,
        member_repo: CompanyMemberRepositoryPort,
        token_repo: CalendarFeedTokenRepositoryPort,
        audit: AuditLogPort,
    ):
        self.member_repo = member_repo
        self.token_repo = token_repo
        self.audit = audit

    async def execute(self, *, user_id: str, company_id: str) -> None:
        membership = await self.member_repo.get_active_membership(user_id, company_id)
        if (
            membership is None
            or not membership.is_active
            or membership.user_id != user_id
            or membership.company_id != company_id
        ):
            raise InactiveMembershipException("Sin membresia activa en la empresa")

        if not await self.token_repo.delete(user_id, company_id):
            raise EntityNotFoundException("No hay token de feed de calendario para esta membresia")

        await self.audit.record(
            action=AuditAction.CALENDAR_FEED_TOKEN_REVOKED,
            actor_id=user_id,
            company_id=company_id,
            target_user_id=user_id,
        )
        await self.token_repo.commit()
