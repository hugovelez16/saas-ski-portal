"""Puerto de lectura de contadores de avisos push por empresa (issue #100).

Solo devuelve agregados: ningun metodo expone title, body, endpoint, p256dh ni auth.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class EventStatusKindCount:
    """Numero de avisos de una pareja (estado, kind) dentro del periodo."""

    status: str
    kind: str
    total: int


@dataclass(frozen=True)
class SubscriptionCounts:
    """Suscripciones de miembros activos: `active` sin `disabled_at`; `disabled` deshabilitadas en el periodo."""

    active: int
    disabled: int


@dataclass(frozen=True)
class PushMemberCounts:
    """Miembros (no dispositivos) de la empresa: `active_members` activos; `with_active_push` de ellos con push
    habilitado en la empresa (#458) y al menos una suscripcion sin `disabled_at`."""

    active_members: int
    with_active_push: int


class NotificationStatsPort(ABC):
    @abstractmethod
    async def count_events_by_status_and_kind(
        self, company_id: str, start: datetime, end: datetime
    ) -> list[EventStatusKindCount]:
        """Avisos de la empresa con `created_at` en [start, end), agrupados por estado y kind."""

    @abstractmethod
    async def count_subscriptions(self, company_id: str, start: datetime, end: datetime) -> SubscriptionCounts:
        """Suscripciones de miembros activos de la empresa; `disabled` cuenta `disabled_at` en [start, end)."""

    @abstractmethod
    async def count_push_members(self, company_id: str) -> PushMemberCounts:
        """Miembros activos de la empresa y los que tienen push activo en ella (estado actual, sin periodo)."""
