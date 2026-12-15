"""Repositorio SQLAlchemy de contadores de avisos push (adaptador de `NotificationStatsPort`, issue #100).

Todas las consultas son agregados filtrados por `company_id`; no se leen title, body, endpoint, p256dh ni auth.
"""

import uuid
from datetime import datetime

import models
from sqlalchemy import and_, distinct, func
from sqlalchemy.orm import Session

from src.push.domain.ports.notification_stats_port import (
    EventStatusKindCount,
    NotificationStatsPort,
    PushMemberCounts,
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

    async def count_push_members(self, company_id: str) -> PushMemberCounts:
        company_uuid = uuid.UUID(str(company_id))
        active_members = (
            self.db.query(func.count(models.CompanyMember.user_id))
            .filter(
                models.CompanyMember.company_id == company_uuid,
                models.CompanyMember.is_active.is_(True),
            )
            .scalar()
        )
        # Miembros, no dispositivos: count distinct por user_id con preferencias de ESA empresa y suscripcion activa.
        with_active_push = (
            self.db.query(func.count(distinct(models.CompanyMember.user_id)))
            .select_from(models.CompanyMember)
            .join(
                models.PushPreferences,
                and_(
                    models.PushPreferences.company_id == models.CompanyMember.company_id,
                    models.PushPreferences.user_id == models.CompanyMember.user_id,
                ),
            )
            .join(
                models.PushSubscription,
                models.PushSubscription.user_id == models.CompanyMember.user_id,
            )
            .filter(
                models.CompanyMember.company_id == company_uuid,
                models.CompanyMember.is_active.is_(True),
                models.PushPreferences.push_enabled.is_(True),
                models.PushSubscription.disabled_at.is_(None),
            )
            .scalar()
        )
        return PushMemberCounts(active_members=active_members or 0, with_active_push=with_active_push or 0)
