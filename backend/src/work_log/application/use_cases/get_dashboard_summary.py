"""
Caso de uso: resumen del dashboard del manager en un rango, con cache de 300 s (#233).

Solo se cachea el resumen de una empresa concreta. Un fallo de la cache (lectura o escritura) se registra
y nunca rompe la respuesta: en ese caso se calcula el resumen. Una empresa inexistente lanza ValueError y no se cachea.
"""

import json
import logging
from datetime import date

from src.work_log.domain.ports.dashboard_query_port import DashboardQueryPort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.services.dashboard_summary_builder import build_dashboard_summary

logger = logging.getLogger(__name__)

DASHBOARD_SUMMARY_CACHE_TTL = 300


def dashboard_cache_key(company_id: str, start_date: date | None, end_date: date | None) -> str:
    # Prefijo dashboard_summary:{company_id}: para que invalidate_company lo borre al escribir turnos.
    inicio = start_date.isoformat() if start_date else ""
    fin = end_date.isoformat() if end_date else ""
    return f"dashboard_summary:{company_id}:{inicio}:{fin}"


class GetDashboardSummaryUseCase:
    def __init__(self, query: DashboardQueryPort, cache: WorkLogSummaryCachePort):
        self.query = query
        self.cache = cache

    async def execute(self, company_id: str, start_date: date | None, end_date: date | None) -> dict:
        key = dashboard_cache_key(company_id, start_date, end_date)
        cached = self._read_cache(key)
        if cached:
            return cached

        summary = await self._compute(company_id, start_date, end_date)
        self._write_cache(key, summary)
        return summary

    async def _compute(self, company_id: str, start_date: date | None, end_date: date | None) -> dict:
        company = await self.query.company(company_id)
        if company is None:
            raise ValueError("Company not found")
        members = await self.query.members(company_id)
        period_logs = await self.query.period_logs(company_id, start_date, end_date)
        today_logs = await self.query.today_logs(company_id, date.today())
        return build_dashboard_summary(company, members, period_logs, today_logs, start_date, end_date)

    def _read_cache(self, key: str) -> dict | None:
        try:
            raw = self.cache.get(key)
            return json.loads(raw) if raw else None
        except Exception as e:
            logger.error(f"Error leyendo cache del dashboard: {e}")
            return None

    def _write_cache(self, key: str, summary: dict) -> None:
        try:
            self.cache.set(key, json.dumps(summary), DASHBOARD_SUMMARY_CACHE_TTL)
        except Exception as e:
            logger.error(f"Error guardando cache del dashboard: {e}")
