"""Caso de uso: purga manual de la auditoria (R-AUD-28) con su apunte en la misma transaccion (R-AUD-01)."""

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from src.audit.domain.constants import AUDIT_PURGED_ACTION
from src.audit.domain.cutoff import validate_purge_before
from src.audit.domain.ports.audit_port import AuditLogPort
from src.audit.domain.ports.audit_query_port import AuditQueryPort


@dataclass(frozen=True)
class PurgeResult:
    before: datetime
    deleted_count: int
    audit_log_id: UUID


class PurgeAuditLogsUseCase:
    def __init__(self, query: AuditQueryPort, audit_log: AuditLogPort):
        self.query = query
        self.audit_log = audit_log

    async def execute(self, *, actor_id: UUID, before: datetime, reason: str | None) -> PurgeResult:
        before_utc = validate_purge_before(before)
        before_aware = before_utc.replace(tzinfo=timezone.utc)
        cutoff_iso = before_aware.isoformat()

        deleted_count = await self.query.purge(before=before_utc, excluded_action=AUDIT_PURGED_ACTION)
        payload = {"before": cutoff_iso, "deleted_count": deleted_count}
        audit_log_id = await self.audit_log.record(
            action=AUDIT_PURGED_ACTION,
            actor_id=actor_id,
            reason=reason,
            new_value=payload,
            extra=payload,
        )
        await self.audit_log.commit()
        return PurgeResult(before=before_aware, deleted_count=deleted_count, audit_log_id=audit_log_id)
