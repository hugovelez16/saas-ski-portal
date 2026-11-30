"""Caso de uso: vista previa de la purga manual de auditoria (R-AUD-28)."""

from datetime import datetime, timezone

from src.audit.domain.constants import AUDIT_PURGED_ACTION
from src.audit.domain.cutoff import validate_purge_before
from src.audit.domain.ports.audit_query_port import AuditQueryPort


class PreviewAuditPurgeUseCase:
    def __init__(self, query: AuditQueryPort):
        self.query = query

    async def execute(self, *, before: datetime) -> tuple[datetime, int]:
        before_utc = validate_purge_before(before)
        count = await self.query.count_purgeable(before=before_utc, excluded_action=AUDIT_PURGED_ACTION)
        return before_utc.replace(tzinfo=timezone.utc), count
