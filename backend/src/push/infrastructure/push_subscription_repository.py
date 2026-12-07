"""Repositorio SQLAlchemy de `push_subscriptions` (adaptador de `PushSubscriptionRepositoryPort`)."""

import uuid
from datetime import datetime

import models
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.push.domain.entities.push_subscription import PushSubscription
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm: models.PushSubscription) -> PushSubscription:
    return PushSubscription(
        id=str(orm.id),
        user_id=str(orm.user_id),
        endpoint=orm.endpoint,
        p256dh=orm.p256dh,
        auth=orm.auth,
        user_agent=orm.user_agent,
        created_at=orm.created_at,
        disabled_at=orm.disabled_at,
        last_success_at=orm.last_success_at,
    )


class SqlAlchemyPushSubscriptionRepository(PushSubscriptionRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _query(self):
        return self.db.query(models.PushSubscription)

    async def upsert(self, sub: PushSubscription) -> PushSubscription:
        # Decision deliberada: si el endpoint ya existe se reasigna al usuario actual (dispositivo compartido:
        # el navegador que registra ahora es quien recibira los avisos de ese endpoint).
        orm = self._query().filter(models.PushSubscription.endpoint == sub.endpoint).one_or_none()
        if orm is None:
            orm = models.PushSubscription(
                id=uuid.UUID(sub.id),
                endpoint=sub.endpoint,
                created_at=sub.created_at,
            )
            self._fill(orm, sub)
            self.db.add(orm)
            try:
                self.db.commit()
            except IntegrityError:
                # Carrera: otra peticion inserto el mismo endpoint entre la consulta y el INSERT.
                self.db.rollback()
                orm = self._query().filter(models.PushSubscription.endpoint == sub.endpoint).one()
                self._fill(orm, sub)
                commit_or_rollback(self.db)
            return _to_domain(orm)
        self._fill(orm, sub)
        commit_or_rollback(self.db)
        return _to_domain(orm)

    @staticmethod
    def _fill(orm: models.PushSubscription, sub: PushSubscription) -> None:
        orm.user_id = uuid.UUID(sub.user_id)
        orm.p256dh = sub.p256dh
        orm.auth = sub.auth
        orm.user_agent = sub.user_agent
        orm.disabled_at = None

    async def list_by_user(self, user_id: str) -> list[PushSubscription]:
        rows = self._query().filter(models.PushSubscription.user_id == uuid.UUID(user_id)).order_by(
            models.PushSubscription.created_at
        )
        return [_to_domain(row) for row in rows.all()]

    async def list_active_by_user(self, user_id: str) -> list[PushSubscription]:
        rows = self._query().filter(
            models.PushSubscription.user_id == uuid.UUID(user_id),
            models.PushSubscription.disabled_at.is_(None),
        )
        return [_to_domain(row) for row in rows.all()]

    async def delete_owned(self, subscription_id: str, user_id: str) -> bool:
        orm = (
            self._query()
            .filter(
                models.PushSubscription.id == uuid.UUID(subscription_id),
                models.PushSubscription.user_id == uuid.UUID(user_id),
            )
            .one_or_none()
        )
        if orm is None:
            return False
        self.db.delete(orm)
        commit_or_rollback(self.db)
        return True

    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        self._query().filter(models.PushSubscription.id == uuid.UUID(subscription_id)).update(
            {models.PushSubscription.last_success_at: at}, synchronize_session=False
        )
        commit_or_rollback(self.db)

    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        self._query().filter(models.PushSubscription.id == uuid.UUID(subscription_id)).update(
            {models.PushSubscription.disabled_at: at}, synchronize_session=False
        )
        commit_or_rollback(self.db)
