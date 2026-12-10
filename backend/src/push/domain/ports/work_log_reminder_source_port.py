"""Puerto de la fuente de turnos proximos para los recordatorios (issue #99)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class UpcomingWorkLog:
    """Turno que empieza en un intervalo. Sin importes, tarifas ni descripcion."""

    company_id: str
    company_name: str
    user_id: str
    work_type: str
    starts_at_utc: datetime


class WorkLogReminderSourcePort(ABC):
    @abstractmethod
    async def list_starting_between(self, start_utc: datetime, end_utc: datetime) -> list[UpcomingWorkLog]:
        """Turnos con hora de inicio (Europe/Madrid) dentro de [start_utc, end_utc], ambos inclusive."""
