"""Caso de uso: parte diario de la empresa (miembros y turnos del dia) (#232)."""

from datetime import date

from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.value_objects.work_log_read_models import DailyReport


def _work_types(definitions: dict) -> dict:
    """Tipos de turno con etiqueta y unidad por defecto; las entradas que no son objetos se descartan."""
    return {
        code: {**definition, "label": str(definition.get("label", code)), "unit": str(definition.get("unit", "hours"))}
        for code, definition in definitions.items()
        if isinstance(definition, dict)
    }


class GetDailyReportUseCase:
    def __init__(self, query: WorkLogQueryPort):
        self.query = query

    async def execute(self, company_id: str, day: date) -> DailyReport:
        """Miembros activos y miembros con turno ese dia, con sus turnos. La empresa la valida la capa HTTP."""
        logs = await self.query.list_for_day(company_id, day)
        log_user_ids = {log.user_id for log in logs}
        all_members = await self.query.daily_report_members(company_id)
        members = [m for m in all_members if m.is_active or m.user_id in log_user_ids]
        definitions = await self.query.company_work_types(company_id)
        return DailyReport(
            company_id=company_id,
            date=day,
            members=members,
            work_types=_work_types(definitions or {}),
            logs=logs,
        )
