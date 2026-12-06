"""Puerto de persistencia de reportes de soporte."""

from abc import ABC, abstractmethod

from src.support.domain.entities.support_report import SupportReport


class SupportReportRepositoryPort(ABC):
    @abstractmethod
    async def add(self, report: SupportReport) -> SupportReport:
        """Guarda el reporte y confirma la transaccion; devuelve el reporte guardado."""
