"""Caso de uso: resumen de facturacion por usuario y tipo de una empresa en un rango (#232)."""

from datetime import date

from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.value_objects.work_log_read_models import BillingSummaryRow


class GetBillingSummaryUseCase:
    def __init__(self, query: WorkLogQueryPort):
        self.query = query

    async def execute(self, company_id: str, start_date: date, end_date: date) -> list[BillingSummaryRow]:
        """Filas de facturacion de la empresa. La autorizacion (rol gestor) la resuelve la capa HTTP."""
        return await self.query.billing_summary(company_id, start_date, end_date)
