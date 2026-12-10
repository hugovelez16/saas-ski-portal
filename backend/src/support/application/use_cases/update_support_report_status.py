"""Caso de uso: cambiar el estado de un reporte de soporte con auditoria (issue #359)."""

from typing import Any

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException
from src.support.domain.entities.support_report import VALID_SUPPORT_REPORT_STATUSES, SupportReportView
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class UpdateSupportReportStatusUseCase:
    def __init__(self, repository: SupportReportRepositoryPort, audit_log: AuditLogPort):
        self._repository = repository
        self._audit_log = audit_log

    async def execute(self, *, actor_id: Any, report_id: str, status: str) -> SupportReportView:
        if status not in VALID_SUPPORT_REPORT_STATUSES:
            raise ValidationDomainException("Estado de reporte invalido")

        current = await self._repository.get_by_id(report_id)
        if current is None:
            raise EntityNotFoundException("Reporte de soporte no encontrado")

        if current.status == status:
            return current

        # R-AUD-01: registrar auditoria antes de update_status para confirmar ambos en la misma transaccion.
        await self._audit_log.record(
            action=AuditAction.SUPPORT_REPORT_STATUS_CHANGED,
            actor_id=actor_id,
            company_id=current.company_id,
            target_user_id=current.user_id,
            old_value={"status": current.status},
            new_value={"status": status},
            extra={"support_report_id": current.id},
        )
        updated = await self._repository.update_status(current.id, status)
        if updated is None:
            raise EntityNotFoundException("Reporte de soporte no encontrado")
        return updated
