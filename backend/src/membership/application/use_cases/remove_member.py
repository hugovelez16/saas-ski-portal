"""Caso de uso: borrado de una membresia (PA cualquiera; manager solo workers de su empresa activa, R-MEM-10)."""

from dataclasses import dataclass
from typing import Optional

import access_policy
from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import MSG_MEMBER_NOT_FOUND, member_snapshot
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, UnauthorizedDomainActionException

REASON_HAS_WORK_LOGS = "has_work_logs"


@dataclass(frozen=True)
class RemoveMemberResult:
    deleted: bool
    deactivated: bool
    reason: Optional[str] = None


class RemoveMemberUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort, audit_log: AuditLogPort):
        self.member_repo = member_repo
        self.audit_log = audit_log

    async def execute(
        self, *, actor_id: str, company_id: str, user_id: str, actor_is_platform_admin: bool = True
    ) -> RemoveMemberResult:
        """Sin turnos borra la membresia; con turnos la desactiva y conserva los turnos."""
        try:
            return await self._execute(
                actor_id=actor_id,
                company_id=company_id,
                user_id=user_id,
                actor_is_platform_admin=actor_is_platform_admin,
            )
        finally:
            # Sin commit, el bloqueo duraria hasta cerrar la sesion y otra peticion detendria el event loop.
            await self.member_repo.release_locks()

    async def _execute(
        self, *, actor_id: str, company_id: str, user_id: str, actor_is_platform_admin: bool = True
    ) -> RemoveMemberResult:
        # Bloquea la fila antes de contar turnos (la carrera con la creacion de
        # turnos sigue anotada en el plan: work_logs no tiene FK a company_members).
        member = await self.member_repo.get_membership(user_id, company_id, for_update=True)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)
        if member.is_manager and not actor_is_platform_admin:
            raise UnauthorizedDomainActionException(access_policy.MSG_FORBIDDEN)

        before = member_snapshot(member)
        if await self.member_repo.count_work_logs(user_id, company_id) > 0:
            if member.is_active:
                member.is_active = False
                await self.audit_log.record(
                    action=AuditAction.MEMBER_DEACTIVATED,
                    actor_id=actor_id,
                    company_id=company_id,
                    target_user_id=user_id,
                    old_value=before,
                    new_value=member_snapshot(member),
                    reason=REASON_HAS_WORK_LOGS,
                )
                await self.member_repo.save(member)
            return RemoveMemberResult(deleted=False, deactivated=True, reason=REASON_HAS_WORK_LOGS)

        await self.audit_log.record(
            action=AuditAction.MEMBER_REMOVED,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=user_id,
            old_value=before,
        )
        await self.member_repo.delete(user_id, company_id)
        return RemoveMemberResult(deleted=True, deactivated=False)
