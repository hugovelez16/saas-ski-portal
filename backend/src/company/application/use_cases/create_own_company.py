"""Caso de uso: alta de trabajo propio por autoservicio (#495). La autorizacion la decide el router (access_policy)."""

from audit import AuditAction

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.autonomous_company import build_autonomous_company, build_sole_worker_member
from src.company.application.use_cases.common import (
    CompanyView,
    company_snapshot,
    has_single_active_member,
    member_snapshot,
)
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import ConflictException, EntityNotFoundException

MAX_OWN_COMPANIES = 5
MSG_MAX_OWN_COMPANIES = f"Has alcanzado el máximo de {MAX_OWN_COMPANIES} empresas propias activas"
MSG_USER_NOT_FOUND = "Usuario no encontrado"
SOURCE_SELF_SERVICE = "self_service_company"


class CreateOwnCompanyUseCase:
    def __init__(
        self,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        user_repo: UserRepositoryPort,
        audit_log: AuditLogPort,
    ):
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.audit_log = audit_log

    async def _count_own_active(self, user_id: str) -> int:
        """Cuenta trabajos propios activos: worker, empresa existente y activa, no gestionada y sin mas miembros."""
        count = 0
        for member in await self.member_repo.list_companies_by_user(user_id, is_active=True):
            if member.role != CompanyRole.WORKER:
                continue
            company = await self.company_repo.get_by_id(member.company_id)
            if company is None or not company.is_active or company.is_managed:
                continue
            if await has_single_active_member(self.member_repo, company.id):
                count += 1
        return count

    async def execute(self, *, user_id: str, name: str) -> CompanyView:
        try:
            return await self._execute(user_id=user_id, name=name)
        finally:
            # Sin commit, el bloqueo duraria hasta cerrar la sesion y otra peticion detendria el event loop.
            await self.user_repo.release_locks()

    async def _execute(self, *, user_id: str, name: str) -> CompanyView:
        # Bloquea la fila del usuario hasta el commit: dos altas simultaneas se serializan y no superan el maximo.
        if await self.user_repo.get_by_id(user_id, for_update=True) is None:
            raise EntityNotFoundException(MSG_USER_NOT_FOUND)
        if await self._count_own_active(user_id) >= MAX_OWN_COMPANIES:
            raise ConflictException(MSG_MAX_OWN_COMPANIES)

        company = build_autonomous_company(name)
        member = build_sole_worker_member(user_id=user_id, company_id=company.id)
        await self.company_repo.save(company, commit=False)
        # La auditoria va antes del commit: la transaccion de la membresia confirma todo a la vez.
        await self.audit_log.record(
            action=AuditAction.COMPANY_CREATED,
            actor_id=user_id,
            company_id=company.id,
            new_value=company_snapshot(company),
            extra={"source": SOURCE_SELF_SERVICE},
        )
        await self.audit_log.record(
            action=AuditAction.MEMBER_ADDED,
            actor_id=user_id,
            company_id=company.id,
            target_user_id=user_id,
            new_value=member_snapshot(member),
            extra={"source": SOURCE_SELF_SERVICE},
        )
        await self.member_repo.save(member)
        return CompanyView(company=company, member=member, role=CompanyRole.WORKER.value)
