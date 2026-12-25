"""Esquemas de v2 de contadores de avisos push por empresa (`GET /v2/admin/companies/{id}/notification-stats`, #100).

La respuesta no contiene title, body, endpoint, p256dh ni auth. Las fechas salen como `from` y `to` (alias de
serializacion); internamente se usan `from_date` y `to_date`.
"""

from datetime import date

from pydantic import Field
from src.push.application.use_cases.get_notification_stats import NotificationStats

from routers.v2.base_schemas import V2Model


class KindCountsOut(V2Model):
    sent: int
    failed: int


class SubscriptionStatsOut(V2Model):
    active: int
    disabled: int


class NotificationStatsOut(V2Model):
    company_id: str
    from_date: date = Field(serialization_alias="from")
    to_date: date = Field(serialization_alias="to")
    sent: int
    failed: int
    discarded: int
    pending: int
    by_kind: dict[str, KindCountsOut]
    subscriptions: SubscriptionStatsOut
    members_with_active_push: int
    active_members: int


def notification_stats_out(stats: NotificationStats) -> NotificationStatsOut:
    return NotificationStatsOut(
        company_id=stats.company_id,
        from_date=stats.from_date,
        to_date=stats.to_date,
        sent=stats.sent,
        failed=stats.failed,
        discarded=stats.discarded,
        pending=stats.pending,
        by_kind={kind: KindCountsOut(sent=c.sent, failed=c.failed) for kind, c in stats.by_kind.items()},
        subscriptions=SubscriptionStatsOut(active=stats.subscriptions.active, disabled=stats.subscriptions.disabled),
        members_with_active_push=stats.members_with_active_push,
        active_members=stats.active_members,
    )
