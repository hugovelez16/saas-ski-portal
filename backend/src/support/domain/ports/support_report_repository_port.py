"""Puerto de persistencia de reportes de soporte."""

from abc import ABC, abstractmethod

from src.support.domain.entities.support_report import SupportReport, SupportReportView


class SupportReportRepositoryPort(ABC):
    @abstractmethod
    async def add(self, report: SupportReport) -> SupportReport:
        """Guarda el reporte y confirma la transaccion; devuelve el reporte guardado."""

    @abstractmethod
    async def list_reports(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[SupportReportView]]:
        """Devuelve (total, pagina) ordenada por fecha descendente con filtros opcionales."""

    @abstractmethod
    async def get_by_id(self, report_id: str) -> SupportReportView | None:
        """Devuelve el detalle de un reporte o None si no existe."""

    @abstractmethod
    async def update_status(self, report_id: str, status: str) -> SupportReportView | None:
        """Actualiza el estado del reporte y confirma la transaccion."""
