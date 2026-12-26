"""Repositorio SQLAlchemy de `notification_events` (adaptador de `NotificationEventRepositoryPort`, issue #97)."""

import uuid
from datetime import datetime, timedelta

import models
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from src.push.domain.entities.notification_event import KIND_WORK_LOG_REMINDER, STATUS_PENDING, NotificationEvent
from src.push.domain.notification_policy import ORPHAN_GRACE_MINUTES
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm: models.NotificationEvent) -> NotificationEvent:
    return NotificationEvent(
        id=str(orm.id),
        company_id=str(orm.company_id) if orm.company_id is not None else None,
        kind=orm.kind,
        target_user_id=str(orm.target_user_id),
        title=orm.title,
        body=orm.body,
        url=orm.url,
        created_by=str(orm.created_by) if orm.created_by else None,
        created_at=orm.created_at,
        sent_at=orm.sent_at,
        status=orm.status,
        attempts=orm.attempts,
        deliver_after=orm.deliver_after,
        expires_at=orm.expires_at,
    )


class SqlAlchemyNotificationEventRepository(NotificationEventRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def add_all(self, events: list[NotificationEvent]) -> None:
        for event in events:
            self.db.add(
                models.NotificationEvent(
                    id=uuid.UUID(event.id),
                    company_id=uuid.UUID(event.company_id) if event.company_id else None,
                    kind=event.kind,
                    target_user_id=uuid.UUID(event.target_user_id),
                    title=event.title,
                    body=event.body,
                    url=event.url,
                    created_by=uuid.UUID(event.created_by) if event.created_by else None,
                    created_at=event.created_at,
                    sent_at=event.sent_at,
                    status=event.status,
                    attempts=event.attempts,
                    deliver_after=event.deliver_after,
                    expires_at=event.expires_at,
                )
            )
        commit_or_rollback(self.db)

    async def get_by_id(self, event_id: str) -> NotificationEvent | None:
        row = self.db.get(models.NotificationEvent, uuid.UUID(str(event_id)))
        return _to_domain(row) if row is not None else None

    async def mark_status(self, event_id: str, status: str, at: datetime | None = None) -> None:
        values: dict = {models.NotificationEvent.status: status}
        if at is not None:
            values[models.NotificationEvent.sent_at] = at
        self.db.query(models.NotificationEvent).filter(
            models.NotificationEvent.id == uuid.UUID(str(event_id))
        ).update(values, synchronize_session=False)
        commit_or_rollback(self.db)

    async def increment_attempts(self, event_id: str) -> int:
        row = self.db.get(models.NotificationEvent, uuid.UUID(str(event_id)))
        row.attempts = (row.attempts or 0) + 1
        commit_or_rollback(self.db)
        return row.attempts

    async def delete_older_than(self, cutoff: datetime, limit: int) -> int:
        old_ids = [
            row_id
            for (row_id,) in self.db.query(models.NotificationEvent.id)
            .filter(models.NotificationEvent.created_at < cutoff)
            .order_by(models.NotificationEvent.created_at.asc())
            .limit(limit)
            .all()
        ]
        if not old_ids:
            return 0
        deleted = (
            self.db.query(models.NotificationEvent)
            .filter(models.NotificationEvent.id.in_(old_ids))
            .delete(synchronize_session=False)
        )
        commit_or_rollback(self.db)
        return deleted

    async def defer(self, event_id: str, deliver_after: datetime) -> None:
        self.db.query(models.NotificationEvent).filter(
            models.NotificationEvent.id == uuid.UUID(str(event_id))
        ).update({models.NotificationEvent.deliver_after: deliver_after}, synchronize_session=False)
        commit_or_rollback(self.db)

    async def list_due_pending_ids(self, now: datetime, limit: int) -> list[str]:
        # Huerfanos (sin deliver_after): solo tras el margen, para no pisar el despacho inmediato del alta (#531).
        due_order = func.coalesce(models.NotificationEvent.deliver_after, models.NotificationEvent.created_at)
        rows = (
            self.db.query(models.NotificationEvent.id)
            .filter(
                models.NotificationEvent.status == STATUS_PENDING,
                or_(
                    and_(
                        models.NotificationEvent.deliver_after.isnot(None),
                        models.NotificationEvent.deliver_after <= now,
                    ),
                    and_(
                        models.NotificationEvent.deliver_after.is_(None),
                        models.NotificationEvent.created_at <= now - timedelta(minutes=ORPHAN_GRACE_MINUTES),
                    ),
                ),
            )
            .order_by(due_order.asc())
            .limit(limit)
            .all()
        )
        return [str(row_id) for (row_id,) in rows]

    async def rollback(self) -> None:
        self.db.rollback()

    async def reminder_exists(self, company_id: str, user_id: str, expires_at: datetime) -> bool:
        found = (
            self.db.query(models.NotificationEvent.id)
            .filter(
                models.NotificationEvent.kind == KIND_WORK_LOG_REMINDER,
                models.NotificationEvent.company_id == uuid.UUID(str(company_id)),
                models.NotificationEvent.target_user_id == uuid.UUID(str(user_id)),
                models.NotificationEvent.expires_at == expires_at,
            )
            .first()
        )
        return found is not None
