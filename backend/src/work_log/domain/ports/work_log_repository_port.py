"""
Puerto de Repositorio para WorkLog.
Los puertos de Company y CompanyMember viven en sus propios contextos.
"""

from abc import ABC, abstractmethod

from src.work_log.domain.entities.work_log import WorkLog


class WorkLogRepositoryPort(ABC):
    @abstractmethod
    async def get_by_id(self, log_id: str) -> WorkLog | None:
        """Sin filtro de empresa: solo para que el router autorice el acceso."""

    @abstractmethod
    async def get_in_company(self, log_id: str, company_id: str | None) -> WorkLog | None:
        """Turno de la empresa indicada; None si no existe o es de otra empresa."""

    @abstractmethod
    async def list_group(self, company_id: str | None, group_id: str) -> list[WorkLog]:
        """Turnos de la misma empresa con ese `group_id` en extra_data."""

    @abstractmethod
    async def list_overlap_candidates(self, log: WorkLog) -> list[WorkLog]:
        """Turnos del mismo usuario y empresa, con otro id, cuyo rango de fechas toca el del turno."""

    @abstractmethod
    async def add(self, log: WorkLog) -> WorkLog:
        """Inserta y confirma."""

    @abstractmethod
    async def add_many(self, logs: list[WorkLog]) -> list[WorkLog]:
        """Inserta todos con un solo commit (todo o nada)."""

    @abstractmethod
    async def update(self, log: WorkLog) -> WorkLog:
        """Persiste los cambios del turno y confirma."""

    @abstractmethod
    async def update_many(self, logs: list[WorkLog]) -> list[WorkLog]:
        """Persiste todos con un solo commit; si falla, deshace todo."""

    @abstractmethod
    async def delete_in_company(self, log_id: str, company_id: str | None) -> bool:
        """Borra el turno solo si es de la empresa; False si no existe o es de otra."""
