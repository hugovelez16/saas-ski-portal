"""Puerto de notificacion de reportes de soporte (correo al equipo)."""

from abc import ABC, abstractmethod

from src.support.domain.entities.support_report import SupportReport


class SupportNotifierPort(ABC):
    @abstractmethod
    async def notify(self, report: SupportReport, reporter_email: str) -> None:
        """Notifica el reporte. Un fallo lanza excepcion; quien llama decide si la absorbe."""
