"""Puerto de consulta del dashboard del manager (#233). Toda consulta recibe la empresa explicita."""

from abc import ABC, abstractmethod
from datetime import date

from src.work_log.domain.value_objects.dashboard_read_models import (
    DashboardCompanyRow,
    DashboardLogRow,
    DashboardMemberRow,
)


class DashboardQueryPort(ABC):
    @abstractmethod
    async def company(self, company_id: str) -> DashboardCompanyRow | None:
        """Empresa o None si no existe."""

    @abstractmethod
    async def members(self, company_id: str) -> list[DashboardMemberRow]:
        """Miembros activos e inactivos, por sort_order asc y joined_at asc."""

    @abstractmethod
    async def period_logs(
        self, company_id: str, start_date: date | None, end_date: date | None
    ) -> list[DashboardLogRow]:
        """Turnos que solapan el rango (end_date >= start_date y start_date <= end_date). Sin fechas, todos."""

    @abstractmethod
    async def today_logs(self, company_id: str, today: date) -> list[DashboardLogRow]:
        """Turnos que cubren el dia (start_date <= today <= end_date)."""
