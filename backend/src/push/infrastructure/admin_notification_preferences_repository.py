"""Repositorio SQLAlchemy de `admin_notification_preferences` (adaptador de `AdminNotificationPreferencesRepositoryPort`,
issue #467)."""

import uuid
from datetime import UTC, datetime

import models
from sqlalchemy.orm import Session

from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
from src.push.domain.ports.admin_notification_preferences_repository_port import (
    AdminNotificationPreferencesRepositoryPort,
)
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm: models.AdminNotificationPreferences) -> AdminNotificationPreferences:
    return AdminNotificationPreferences(
        user_id=str(orm.user_id),
        push_enabled=orm.push_enabled,
        push_support_reports=orm.push_support_reports,
        push_registrations=orm.push_registrations,
        push_operational_alerts=orm.push_operational_alerts,
        email_support_reports=orm.email_support_reports,
        email_operational_alerts=orm.email_operational_alerts,
        quiet_hours=dict(orm.quiet_hours) if orm.quiet_hours else None,
        consent_at=orm.consent_at,
        consent_revoked_at=orm.consent_revoked_at,
    )


class SqlAlchemyAdminNotificationPreferencesRepository(AdminNotificationPreferencesRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def get(self, user_id: str) -> AdminNotificationPreferences | None:
        row = self.db.get(models.AdminNotificationPreferences, uuid.UUID(str(user_id)))
        return _to_domain(row) if row is not None else None

    async def save(self, preferences: AdminNotificationPreferences) -> AdminNotificationPreferences:
        user_id = uuid.UUID(str(preferences.user_id))
        row = self.db.get(models.AdminNotificationPreferences, user_id)
        if row is None:
            row = models.AdminNotificationPreferences(user_id=user_id)
            self.db.add(row)
        row.push_enabled = preferences.push_enabled
        row.push_support_reports = preferences.push_support_reports
        row.push_registrations = preferences.push_registrations
        row.push_operational_alerts = preferences.push_operational_alerts
        row.email_support_reports = preferences.email_support_reports
        row.email_operational_alerts = preferences.email_operational_alerts
        row.quiet_hours = preferences.quiet_hours
        row.consent_at = preferences.consent_at
        row.consent_revoked_at = preferences.consent_revoked_at
        row.updated_at = datetime.now(UTC)
        commit_or_rollback(self.db)
        self.db.refresh(row)
        return _to_domain(row)
