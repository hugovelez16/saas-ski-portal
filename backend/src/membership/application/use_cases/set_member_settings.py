"""Caso de uso: edicion de los ajustes de una membresia (la politica de acceso la decide el router)."""

from typing import Any, Dict

from contracts import validate_member_settings

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.company.application.use_cases.common import MSG_MEMBER_NOT_FOUND, MemberDetail
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException


class SetMemberSettingsUseCase:
    def __init__(self, member_repo: CompanyMemberRepositoryPort, user_repo: UserRepositoryPort):
        self.member_repo = member_repo
        self.user_repo = user_repo

    async def execute(self, *, company_id: str, user_id: str, settings: Dict[str, Any]) -> MemberDetail:
        """Aplica la lista blanca de claves de usuario (M2) tambien aqui, no solo en el esquema HTTP.

        No genera evento de auditoria.
        """
        try:
            validated = validate_member_settings(settings)
        except ValueError as exc:
            raise ValidationDomainException(str(exc)) from exc

        member = await self.member_repo.get_membership(user_id, company_id)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)
        user = await self.user_repo.get_by_id(user_id)
        member.settings = validated
        return MemberDetail(member=await self.member_repo.save(member), user=user)
