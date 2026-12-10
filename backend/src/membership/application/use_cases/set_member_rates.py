"""Caso de uso: edicion de tarifas de una membresia (la politica de acceso la decide el router)."""

from typing import Any, Dict

from audit import AuditAction
from contracts import validate_tax_overrides

from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import (
    MSG_COMPANY_NOT_FOUND,
    MSG_MEMBER_NOT_FOUND,
    MSG_UNKNOWN_SHIFT_TYPE,
    MemberDetail,
)
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException


class SetMemberRatesUseCase:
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

    async def execute(
        self,
        *,
        actor_id: str,
        company_id: str,
        user_id: str,
        rates_config: Dict[str, Any],
        is_gross: bool | None = None,
    ) -> MemberDetail:
        """`rates_config` llega ya validado (RatesConfig) y en JSON plano; se guarda tal cual, siempre con evento.

        `is_gross` es un ajuste del miembro (R-TAR-05): None conserva el valor actual. Un unico evento
        `member.rates_changed` recoge tarifas y bruto/neto con valor anterior y nuevo (R-AUD-20).
        """
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)
        member = await self.member_repo.get_membership(user_id, company_id)

        # Solo se exige definicion a los tipos nuevos: los ya presentes en la tarifa del miembro se conservan
        # aunque el tipo se haya retirado de la empresa. Este chequeo precede al 404 del miembro.
        definitions = company.worklog_definitions or {}
        existing = set((member.rates_config or {}).keys()) if member is not None else set()
        if any(shift_type not in definitions for shift_type in rates_config if shift_type not in existing):
            raise ValidationDomainException(MSG_UNKNOWN_SHIFT_TYPE)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)

        existing_rates = member.rates_config or {}
        for shift_type, entry in rates_config.items():
            if not isinstance(entry, dict):
                continue
            existing_entry = existing_rates.get(shift_type) if isinstance(existing_rates.get(shift_type), dict) else {}
            try:
                validate_tax_overrides(
                    entry.get("tax_overrides"),
                    company_tax_config=company.tax_config,
                    is_managed=bool(company.is_managed),
                    existing_overrides=existing_entry.get("tax_overrides"),
                )
            except ValueError as exc:
                raise ValidationDomainException(str(exc)) from exc

        user = await self.user_repo.get_by_id(user_id)
        old_rates = member.rates_config
        old_is_gross = bool(member.is_gross)
        member.rates_config = rates_config
        if is_gross is not None:
            member.is_gross = is_gross
        await self.audit_log.record(
            action=AuditAction.MEMBER_RATES_CHANGED,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=user_id,
            old_value={"rates_config": old_rates, "is_gross": old_is_gross},
            new_value={"rates_config": rates_config, "is_gross": bool(member.is_gross)},
        )
        return MemberDetail(member=await self.member_repo.save(member), user=user)
