"""
Puerto de consulta de turnos (lectura). Implementacion SQLAlchemy en infrastructure (#232).

Todas las operaciones reciben la empresa o el filtro explicito; ninguna devuelve datos sin filtrar.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.domain.value_objects.work_log_read_models import (
    BillingSummaryRow,
    DailyReportMemberRow,
    SummaryRows,
)


class WorkLogQueryPort(ABC):
    @abstractmethod
    async def list(self, f: WorkLogFilter, skip: int, limit: int) -> list[WorkLog]:
        """Turnos del filtro, orden start_date desc, start_time desc, id desc."""

    @abstractmethod
    async def count(self, f: WorkLogFilter) -> int:
        """Total de turnos del filtro (sin paginar)."""

    @abstractmethod
    async def list_for_day(self, company_id: str, day: date) -> list[WorkLog]:
        """Turnos de la empresa que cubren el dia (incluye los que cruzan medianoche), orden start_time asc, id asc."""

    @abstractmethod
    async def summary_rows(self, f: WorkLogFilter) -> SummaryRows:
        """Filas crudas de los agregados del filtro (totales, por tipo, por dia, por usuario e importes)."""

    @abstractmethod
    async def billing_summary(self, company_id: str, start_date: date, end_date: date) -> list[BillingSummaryRow]:
        """Facturacion por usuario y tipo de la empresa en el rango."""

    @abstractmethod
    async def daily_report_members(self, company_id: str) -> list[DailyReportMemberRow]:
        """Todos los miembros de la empresa, orden sort_order asc y joined_at asc (sin filtrar por actividad)."""

    @abstractmethod
    async def company_work_types(self, company_id: str) -> dict:
        """worklog_definitions de la empresa, o {} si no existe."""
