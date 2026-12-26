"""Caso de uso: recalculo de turnos con un plus marcado sin importe en la tarifa (#564, R-TAR-31).

La vista previa (dry_run) y la aplicacion usan el mismo calculo. La politica de acceso la decide el router (R-TAR-23).
La auditoria de cada turno cambiado es R-AUD-36.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import MSG_COMPANY_NOT_FOUND, MSG_MEMBER_NOT_FOUND
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, InactiveMembershipException
from src.work_log.application.use_cases.write_common import MSG_NO_ACTIVE_MEMBERSHIP, apply_update
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort
from src.work_log.domain.services.missing_extras_recalculation import pending_extras, recalculate_with_priced_extras
from src.work_log.domain.value_objects.money import round_cents, safe_decimal


@dataclass(frozen=True)
class _Cambio:
    log: WorkLog
    extras: list[str]
    faltantes_antes: list[str]
    calc: dict


def _cents(valor: Any) -> Decimal:
    return round_cents(safe_decimal(valor))


def _precios_vigentes(member, tipo: str, faltantes: list[str]) -> dict[str, Any]:
    """Importe vigente de cada plus faltante en la tarifa del miembro; omite los que no tienen importe (None)."""
    rates = member.rates_config if isinstance(member.rates_config, dict) else {}
    entrada = rates.get(tipo)
    extras = entrada.get("extras") if isinstance(entrada, dict) else None
    if not isinstance(extras, dict):
        return {}
    precios = {}
    for plus in faltantes:
        entrada_plus = extras.get(plus)
        valor = entrada_plus.get("value") if isinstance(entrada_plus, dict) else None
        if valor is not None:
            precios[plus] = valor
    return precios


def _item(cambio: _Cambio) -> dict:
    log, calc = cambio.log, cambio.calc
    return {
        "work_log_id": str(log.id),
        "type": log.type,
        "start_date": log.start_date,
        "end_date": log.end_date,
        "extras": cambio.extras,
        "current_net_amount": float(_cents(log.net_amount)),
        "current_gross_amount": float(_cents(log.gross_amount)),
        "new_net_amount": float(_cents(calc["net_amount"])),
        "new_gross_amount": float(_cents(calc["gross_amount"])),
    }


def _respuesta(cambios: list[_Cambio], pending_count: int) -> dict:
    total_actual = sum((_cents(c.log.gross_amount) for c in cambios), Decimal("0"))
    total_nuevo = sum((_cents(c.calc["gross_amount"]) for c in cambios), Decimal("0"))
    return {
        "items": [_item(c) for c in cambios],
        "count": len(cambios),
        "pending_count": pending_count,
        "current_gross_total": float(total_actual),
        "new_gross_total": float(total_nuevo),
    }


class RecalculateMissingExtrasUseCase:
    def __init__(
        self,
        work_log_repo: WorkLogRepositoryPort,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        audit_log: AuditLogPort,
        cache: DashboardCachePort,
    ):
        self.work_log_repo = work_log_repo
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.audit_log = audit_log
        self.cache = cache

    async def execute(
        self,
        *,
        actor_id: str,
        company_id: str,
        user_id: str,
        start_date: date,
        end_date: date,
        dry_run: bool,
    ) -> dict:
        """Recalcula los turnos del miembro en el rango que tienen un plus sin importe y ya tienen importe vigente.

        Con dry_run no escribe nada. Sin cambios no escribe ni invalida la cache. Turnos que no se pueden
        calcular o sin importe vigente cuentan en pending_count.
        """
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)
        member = await self.member_repo.get_membership(user_id, company_id)
        if member is None:
            raise EntityNotFoundException(MSG_MEMBER_NOT_FOUND)
        if not member.is_active:
            raise InactiveMembershipException(MSG_NO_ACTIVE_MEMBERSHIP)

        try:
            cambios, pending_count = await self._calcular(
                company, member, company_id, user_id, start_date, end_date, for_update=not dry_run
            )
            # La respuesta se fija antes de escribir: aplicar muta los turnos y los importes actuales dejarian de serlo
            respuesta = _respuesta(cambios, pending_count)
            if not dry_run and cambios:
                await self._aplicar(actor_id, company_id, user_id, cambios)
            return respuesta
        finally:
            # Sin commit, el bloqueo duraria hasta cerrar la sesion y otra aplicacion sincrona detendria el event loop.
            # Tras el commit de update_many no tiene efecto.
            if not dry_run:
                await self.work_log_repo.release_locks()

    async def _calcular(
        self, company, member, company_id, user_id, start_date, end_date, *, for_update: bool
    ) -> tuple[list[_Cambio], int]:
        """Calculo sin escrituras: cambios a aplicar (por fecha de inicio) y turnos pendientes.

        Con for_update bloquea los turnos del rango hasta el commit o hasta release_locks (R-TAR-31)."""
        defs = company.worklog_definitions if isinstance(company.worklog_definitions, dict) else {}
        logs = await self.work_log_repo.list_member_range(
            company_id, user_id, start_date, end_date, for_update=for_update
        )
        cambios: list[_Cambio] = []
        pending_count = 0
        for log in logs:
            faltantes = pending_extras(log)
            if not faltantes:
                continue
            precios = _precios_vigentes(member, log.type, faltantes)
            if not precios:
                pending_count += 1
                continue
            try:
                calc = recalculate_with_priced_extras(log, precios, defs.get(log.type), company.tax_config)
            except ValueError:
                # MissingWorklogUnitError, MissingWorklogDatesError y UnknownWorkLogTypeError heredan de ValueError
                pending_count += 1
                continue
            cambios.append(_Cambio(log=log, extras=sorted(precios), faltantes_antes=faltantes, calc=calc))
        return cambios, pending_count

    async def _aplicar(self, actor_id, company_id, user_id, cambios: list[_Cambio]) -> None:
        """Audita cada turno antes de escribir: el commit de update_many confirma auditoria y cambios juntos."""
        for cambio in cambios:
            log, calc = cambio.log, cambio.calc
            await self.audit_log.record(
                action=AuditAction.WORK_LOG_AMOUNT_RECALCULATED,
                actor_id=actor_id,
                company_id=company_id,
                target_user_id=user_id,
                old_value={
                    "gross_amount": float(_cents(log.gross_amount)),
                    "net_amount": float(_cents(log.net_amount)),
                    "missing_extras": cambio.faltantes_antes,
                },
                new_value={
                    "gross_amount": float(_cents(calc["gross_amount"])),
                    "net_amount": float(_cents(calc["net_amount"])),
                    "missing_extras": calc["snapshot"].get("missing_extras", []),
                },
                extra={"work_log_id": str(log.id), "extras": cambio.extras},
            )
            apply_update(log, {}, calc)
        await self.work_log_repo.update_many([c.log for c in cambios])
        self.cache.invalidate_company(company_id)
