"""
Caso de uso: resumen de turnos en un rango (totales, por tipo, por dia y por usuario) con cache de 300 s (#232).

Solo se cachea el resumen de una empresa concreta. Un fallo de la cache (lectura o escritura) se registra
y nunca rompe la respuesta: en ese caso se calcula el resumen.
"""

import json
import logging
from datetime import date

from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.services.work_log_summary_builder import build_work_log_summary
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter

logger = logging.getLogger(__name__)

WORK_LOG_SUMMARY_CACHE_TTL = 300


def summary_cache_key(company_id: str, user_id: str | None, start_date: date, end_date: date) -> str:
    # Prefijo dashboard_summary:{company_id}: para que invalidate_company lo borre al escribir turnos.
    return f"dashboard_summary:{company_id}:wls:{user_id or '-'}:{start_date.isoformat()}:{end_date.isoformat()}"


class GetWorkLogSummaryUseCase:
    def __init__(self, query: WorkLogQueryPort, cache: WorkLogSummaryCachePort):
        self.query = query
        self.cache = cache

    async def execute(self, f: WorkLogFilter) -> dict:
        """Resumen del filtro. start_date y end_date son obligatorios."""
        if f.start_date is None or f.end_date is None:
            raise ValueError("El resumen de turnos requiere start_date y end_date")
        if not f.company_id:
            return await self._compute(f)

        key = summary_cache_key(
            str(f.company_id), str(f.user_id) if f.user_id else None, f.start_date, f.end_date
        )
        cached = self._read_cache(key)
        if cached:
            return cached

        summary = await self._compute(f)
        self._write_cache(key, summary)
        return summary

    async def _compute(self, f: WorkLogFilter) -> dict:
        rows = await self.query.summary_rows(f)
        return build_work_log_summary(rows, f.start_date, f.end_date)

    def _read_cache(self, key: str) -> dict | None:
        try:
            raw = self.cache.get(key)
            return json.loads(raw) if raw else None
        except Exception as e:
            logger.error(f"Error leyendo cache de resumen de turnos: {e}")
            return None

    def _write_cache(self, key: str, summary: dict) -> None:
        try:
            self.cache.set(key, json.dumps(summary), WORK_LOG_SUMMARY_CACHE_TTL)
        except Exception as e:
            logger.error(f"Error guardando cache de resumen de turnos: {e}")
