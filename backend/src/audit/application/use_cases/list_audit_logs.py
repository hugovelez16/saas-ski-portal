"""Caso de uso: consultar el registro de auditoria de la plataforma (solo PA, comprobado en el router)."""

from datetime import datetime
from uuid import UUID

from src.audit.domain.cutoff import to_naive_utc
from src.audit.domain.entities.audit_log_entry import AuditLogEntry
from src.audit.domain.ports.audit_query_port import AuditQueryPort
from src.shared.domain.domain_exceptions import ValidationDomainException


class ListAuditLogsUseCase:
    def __init__(self, query: AuditQueryPort):
        self.query = query

    async def execute(
        self,
        *,
        company_id: UUID | None,
        actor_user_id: UUID | None,
        target_user_id: UUID | None,
        action: str | None,
        from_date: datetime | None,
        to_date: datetime | None,
        limit: int,
        offset: int,
    ) -> tuple[int, list[AuditLogEntry]]:
        from_naive = to_naive_utc(from_date)
        to_naive = to_naive_utc(to_date)
        if from_naive is not None and to_naive is not None and from_naive > to_naive:
            raise ValidationDomainException("'from' no puede ser posterior a 'to'")
        return await self.query.list_logs(
            company_id=company_id,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            action=action,
            from_date=from_naive,
            to_date=to_naive,
            limit=limit,
            offset=offset,
        )
