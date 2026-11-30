"""Caso de uso: catalogo de acciones de auditoria conocidas."""

from src.audit.domain.ports.audit_query_port import AuditQueryPort


class ListAuditActionsUseCase:
    def __init__(self, query: AuditQueryPort):
        self.query = query

    async def execute(self) -> list[str]:
        return self.query.known_actions()
