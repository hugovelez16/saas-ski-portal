"""Caso de uso: contadores de avisos push de una empresa para el PA (issue #100).

Periodo: `from` y `to` son fechas UTC inclusivas. Los avisos se cuentan con `created_at` en
[from 00:00 UTC, to + 1 dia 00:00 UTC). Sin fechas, el periodo son los ultimos 30 dias (hoy incluido).
La autorizacion la decide el router (solo PA fuera de "ver como").
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.push.domain.entities.notification_event import (
    KINDS,
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
)
from src.push.domain.notification_policy import RETENTION_DAYS
from src.push.domain.ports.notification_stats_port import NotificationStatsPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException

MSG_COMPANY_NOT_FOUND = "Empresa no encontrada."
MSG_FROM_AFTER_TO = "La fecha 'from' no puede ser posterior a 'to'"
MSG_RANGE_TOO_LONG = f"El rango no puede superar {RETENTION_DAYS} dias"
DEFAULT_PERIOD_DAYS = 30


@dataclass(frozen=True)
class KindCounts:
    sent: int
    failed: int


@dataclass(frozen=True)
class SubscriptionStats:
    active: int
    disabled: int


@dataclass(frozen=True)
class NotificationStats:
    company_id: str
    from_date: date
    to_date: date
    sent: int
    failed: int
    discarded: int
    pending: int
    by_kind: dict[str, KindCounts]
    subscriptions: SubscriptionStats
    active_members: int
    members_with_active_push: int


class GetNotificationStatsUseCase:
    def __init__(self, company_repo: CompanyRepositoryPort, stats_port: NotificationStatsPort):
        self._company_repo = company_repo
        self._stats = stats_port

    async def execute(
        self, company_id, from_date: date | None = None, to_date: date | None = None
    ) -> NotificationStats:
        """Contadores del periodo; 422 si el periodo es invalido y 404 si la empresa no existe."""
        today = datetime.now(UTC).date()
        if to_date is None:
            to_date = today
        try:
            if from_date is None:
                from_date = to_date - timedelta(days=DEFAULT_PERIOD_DAYS - 1)
            _ = to_date + timedelta(days=1)
        except OverflowError:
            raise ValidationDomainException(MSG_RANGE_TOO_LONG) from None
        if from_date > to_date:
            raise ValidationDomainException(MSG_FROM_AFTER_TO)
        if (to_date - from_date).days + 1 > RETENTION_DAYS:
            raise ValidationDomainException(MSG_RANGE_TOO_LONG)

        company = await self._company_repo.get_by_id(str(company_id))
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        start = datetime.combine(from_date, time.min, tzinfo=UTC)
        end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
        company_key = str(company_id)

        events = await self._stats.count_events_by_status_and_kind(company_key, start, end)
        subs = await self._stats.count_subscriptions(company_key, start, end)
        members = await self._stats.count_push_members(company_key)

        totals = {STATUS_SENT: 0, STATUS_FAILED: 0, STATUS_DISCARDED: 0, STATUS_PENDING: 0}
        by_kind = {kind: {"sent": 0, "failed": 0} for kind in KINDS}
        for row in events:
            if row.status in totals:
                totals[row.status] += row.total
            if row.kind in by_kind and row.status in (STATUS_SENT, STATUS_FAILED):
                key = "sent" if row.status == STATUS_SENT else "failed"
                by_kind[row.kind][key] += row.total

        return NotificationStats(
            company_id=company_key,
            from_date=from_date,
            to_date=to_date,
            sent=totals[STATUS_SENT],
            failed=totals[STATUS_FAILED],
            discarded=totals[STATUS_DISCARDED],
            pending=totals[STATUS_PENDING],
            by_kind={kind: KindCounts(**counts) for kind, counts in by_kind.items()},
            subscriptions=SubscriptionStats(active=subs.active, disabled=subs.disabled),
            active_members=members.active_members,
            members_with_active_push=members.with_active_push,
        )
