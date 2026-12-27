"""
Puerto de Repositorio para WorkLog.
Los puertos de Company y CompanyMember viven en sus propios contextos.
"""

from abc import ABC, abstractmethod
from datetime import date

from src.work_log.domain.entities.work_log import WorkLog


# Orden de bloqueo (#591): todo bloqueo de varios turnos se adquiere por id ascendente. Asi la edicion de grupo
# y el recalculo (R-TAR-31) no pueden interbloquearse al bloquear los mismos turnos en orden distinto.
class WorkLogRepositoryPort(ABC):
    @abstractmethod
    async def get_by_id(self, log_id: str) -> WorkLog | None:
        """Sin filtro de empresa: solo para que el router autorice el acceso."""

    @abstractmethod
    async def get_in_company(self, log_id: str, company_id: str | None, *, for_update: bool = False) -> WorkLog | None:
        """Turno de la empresa indicada; None si no existe o es de otra empresa.

        `for_update=True` bloquea la fila hasta el fin de la transaccion (ver release_locks)."""

    @abstractmethod
    async def list_group(self, company_id: str | None, group_id: str, *, for_update: bool = False) -> list[WorkLog]:
        """Turnos de la misma empresa con ese `group_id` en extra_data.

        `for_update=True` bloquea las filas en orden de id ascendente (ver comentario sobre la clase)."""

    @abstractmethod
    async def list_member_range(
        self, company_id: str, user_id: str, start_date: date, end_date: date, *, for_update: bool = False
    ) -> list[WorkLog]:
        """Turnos del usuario en la empresa que solapan el rango (end_date >= desde, start_date <= hasta),
        ordenados por start_date, start_time e id.

        `for_update=True` bloquea las filas en orden de id ascendente y devuelve el mismo orden de fechas, para no
        pisar ediciones concurrentes ni auditar dos veces el mismo turno (R-TAR-31)."""

    @abstractmethod
    async def release_locks(self) -> None:
        """Cierra la transaccion abierta sin confirmar nada y libera los bloqueos de los `for_update=True`
        de get_in_company, list_group y list_member_range. Tras un commit no tiene efecto."""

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
