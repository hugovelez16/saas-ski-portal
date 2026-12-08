"""Repositorio SQLAlchemy de `calendar_feed_tokens` (adaptador de `CalendarFeedTokenRepositoryPort`, issue #128)."""

import uuid

import models
from sqlalchemy.orm import Session

from src.membership.domain.entities.calendar_feed_token import CalendarFeedToken
from src.membership.domain.ports.calendar_feed_token_repository_port import CalendarFeedTokenRepositoryPort


def _to_domain(orm: models.CalendarFeedToken) -> CalendarFeedToken:
    return CalendarFeedToken(
        user_id=str(orm.user_id),
        company_id=str(orm.company_id),
        token_hash=orm.token_hash,
        created_at=orm.created_at,
    )


class SqlAlchemyCalendarFeedTokenRepository(CalendarFeedTokenRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _query(self):
        return self.db.query(models.CalendarFeedToken)

    def _row(self, user_id: str, company_id: str):
        return (
            self._query()
            .filter(
                models.CalendarFeedToken.user_id == uuid.UUID(user_id),
                models.CalendarFeedToken.company_id == uuid.UUID(company_id),
            )
            .one_or_none()
        )

    async def get(self, user_id: str, company_id: str) -> CalendarFeedToken | None:
        orm = self._row(user_id, company_id)
        return _to_domain(orm) if orm is not None else None

    async def save(self, token: CalendarFeedToken) -> CalendarFeedToken:
        orm = self._row(token.user_id, token.company_id)
        if orm is None:
            orm = models.CalendarFeedToken(
                user_id=uuid.UUID(token.user_id),
                company_id=uuid.UUID(token.company_id),
            )
            self.db.add(orm)
        orm.token_hash = token.token_hash
        if token.created_at is not None:
            orm.created_at = token.created_at
        self.db.flush()
        return _to_domain(orm)

    async def delete(self, user_id: str, company_id: str) -> bool:
        orm = self._row(user_id, company_id)
        if orm is None:
            return False
        self.db.delete(orm)
        self.db.flush()
        return True

    async def commit(self) -> None:
        self.db.commit()
