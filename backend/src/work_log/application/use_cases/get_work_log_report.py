"""Caso de uso: informe de turnos (resumen y filas paginadas opcionales) para el modulo Informes (#232)."""

from src.work_log.application.use_cases.get_work_log_summary import GetWorkLogSummaryUseCase
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter


class GetWorkLogReportUseCase:
    def __init__(self, query: WorkLogQueryPort, summary_use_case: GetWorkLogSummaryUseCase):
        self.query = query
        self.summary_use_case = summary_use_case

    async def execute(
        self, f: WorkLogFilter, skip: int, limit: int, include_logs: bool
    ) -> tuple[list[WorkLog], int, dict]:
        """Devuelve (filas, total, resumen). Sin include_logs las filas son [] y el total es logs_count del resumen."""
        summary = await self.summary_use_case.execute(f)
        if include_logs:
            items = await self.query.list(f, skip, limit)
            total = await self.query.count(f)
        else:
            items = []
            total = int(summary["totals"]["logs_count"])
        return items, total, summary
