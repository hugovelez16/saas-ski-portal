"""Repositorio SQLAlchemy de contadores de avisos push (adaptador de `NotificationStatsPort`, issue #100).

Todas las consultas son agregados filtrados por `company_id`; no se leen title, body, endpoint, p256dh ni auth.
"""

import uuid
from datetime import datetime

import models
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.push.domain.ports.notification_stats_port import (
    EventStatusKindCount,
    NotificationStatsPort,
    SubscriptionCounts,
)


class SqlAlchemyNotificationStatsRepository(NotificationStatsPort):
    def __init__(self, db: Session):
        self.db = db

    async def count_events_by_status_and_kind(
        self, company_id: str, start: datetime, end: datetime
    ) -> list[EventStatusKindCount]:
        rows = (
            self.db.query(
                models.NotificationEvent.status,
                models.NotificationEvent.kind,
                func.count(models.NotificationEvent.id),
            )
            .filter(
                models.NotificationEvent.company_id == uuid.UUID(str(company_id)),
                models.NotificationEvent.created_at >= start,
                models.NotificationEvent.created_at < end,
            )
            .group_by(models.NotificationEvent.status, models.NotificationEvent.kind)
            .all()
        )
        return [EventStatusKindCount(status=status, kind=kind, total=total) for status, kind, total in rows]

    async def count_subscriptions(self, company_id: str, start: datetime, end: datetime) -> SubscriptionCounts:
        # Solo suscripciones de miembros activos de la empresa (join por user_id con company_members).
        base = (
            self.db.query(models.PushSubscription.id)
            .join(models.CompanyMember, models.CompanyMember.user_id == models.PushSubscription.user_id)
            .filter(
                models.CompanyMember.company_id == uuid.UUID(str(company_id)),
                models.CompanyMember.is_active.is_(True),
            )
        )
        active = base.filter(models.PushSubscription.disabled_at.is_(None)).count()
        disabled = base.filter(
            models.PushSubscription.disabled_at >= start,
            models.PushSubscription.disabled_at < end,
        ).count()
        return SubscriptionCounts(active=active, disabled=disabled)
