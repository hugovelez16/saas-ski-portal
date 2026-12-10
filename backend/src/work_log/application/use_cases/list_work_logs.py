"""Caso de uso: listado paginado de turnos con total para la cabecera X-Total-Count (#232)."""

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter


class ListWorkLogsUseCase:
    def __init__(self, query: WorkLogQueryPort):
        self.query = query

    async def execute(self, f: WorkLogFilter, skip: int, limit: int) -> tuple[list[WorkLog], int]:
        """Devuelve la pagina de turnos y el total que cumplen el filtro (sin paginar)."""
        items = await self.query.list(f, skip, limit)
        total = await self.query.count(f)
        return items, total
