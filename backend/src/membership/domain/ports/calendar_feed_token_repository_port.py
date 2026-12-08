"""Puerto de repositorio para los tokens del feed iCal (`calendar_feed_tokens`, issue #128)."""

from abc import ABC, abstractmethod

from src.membership.domain.entities.calendar_feed_token import CalendarFeedToken


class CalendarFeedTokenRepositoryPort(ABC):
    @abstractmethod
    async def get(self, user_id: str, company_id: str) -> CalendarFeedToken | None:
        pass

    @abstractmethod
    async def save(self, token: CalendarFeedToken) -> CalendarFeedToken:
        """Upsert por (user_id, company_id). No hace commit."""
        pass

    @abstractmethod
    async def delete(self, user_id: str, company_id: str) -> bool:
        """Devuelve True si borro una fila. No hace commit."""
        pass

    @abstractmethod
    async def commit(self) -> None:
        pass
