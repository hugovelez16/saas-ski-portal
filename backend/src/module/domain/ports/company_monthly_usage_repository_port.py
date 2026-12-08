"""Puerto de repositorio del pico mensual de miembros por empresa (issue #280, R-MOD-23)."""

from abc import ABC, abstractmethod
from datetime import date
from typing import Any, List, Optional

from src.module.domain.entities.company_monthly_usage import CompanyMonthlyUsage


class CompanyMonthlyUsageRepositoryPort(ABC):
    @abstractmethod
    async def get(self, company_id: Any, month: date) -> Optional[CompanyMonthlyUsage]:
        """Pico de la empresa en el mes (`month` ya normalizado al dia 1), o None si no existe."""

    @abstractmethod
    async def list_by_month(self, month: date) -> List[CompanyMonthlyUsage]:
        """Picos de todas las empresas en el mes (`month` ya normalizado al dia 1); lista vacia si no hay filas."""

    @abstractmethod
    async def raise_peak(self, company_id: Any, month: date, *, monitors: int, managers: int) -> None:
        """Inserta la fila o sube cada pico a max(actual, nuevo); nunca baja. Hace flush, no commit."""
