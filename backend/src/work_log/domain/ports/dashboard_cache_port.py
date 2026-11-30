"""Puerto de la cache del dashboard: las escrituras de turnos la invalidan."""

from abc import ABC, abstractmethod


class DashboardCachePort(ABC):
    @abstractmethod
    def invalidate_company(self, company_id: str) -> None:
        """Descarta el resumen cacheado de la empresa. Contrato: nunca lanza."""
