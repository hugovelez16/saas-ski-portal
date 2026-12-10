"""Puerto de lectura y purga de la auditoria (consulta de plataforma, R-AUD-07 y R-AUD-28)."""

from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from src.audit.domain.entities.audit_log_entry import AuditLogEntry


class AuditQueryPort(ABC):
    @abstractmethod
    async def list_logs(
        self,
        *,
        company_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        target_user_id: UUID | None = None,
        action: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[AuditLogEntry]]:
        """Total y pagina de eventos (created_at desc, id desc). Fechas en UTC naive."""

    @abstractmethod
    async def count_purgeable(self, *, before: datetime, excluded_action: str) -> int:
        """Cuenta los eventos con created_at < before cuya accion no es excluded_action."""

    @abstractmethod
    async def purge(self, *, before: datetime, excluded_action: str) -> int:
        """Borra esos eventos sin confirmar la transaccion y devuelve cuantos."""

    @abstractmethod
    def known_actions(self) -> list[str]:
        """Catalogo ordenado de acciones conocidas, incluidas las legacy."""
