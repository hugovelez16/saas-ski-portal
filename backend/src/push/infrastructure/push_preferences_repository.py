"""Repositorio SQLAlchemy de `push_preferences` (adaptador de `PushPreferencesRepositoryPort`, issue #99)."""

import uuid
from datetime import UTC, datetime

import models
from sqlalchemy.orm import Session

from src.push.domain.entities.push_preferences import PushPreferences
from src.push.domain.ports.push_preferences_repository_port import PushPreferencesRepositoryPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm: models.PushPreferences) -> PushPreferences:
    return PushPreferences(
        company_id=str(orm.company_id),
        user_id=str(orm.user_id),
        push_enabled=orm.push_enabled,
        push_work_logs=orm.push_work_logs,
        push_broadcasts=orm.push_broadcasts,
        quiet_hours=dict(orm.quiet_hours) if orm.quiet_hours else None,
        consent_at=orm.consent_at,
        consent_revoked_at=orm.consent_revoked_at,
    )


class SqlAlchemyPushPreferencesRepository(PushPreferencesRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def get(self, company_id: str, user_id: str) -> PushPreferences | None:
        row = (
            self.db.query(models.PushPreferences)
            .filter(
                models.PushPreferences.company_id == uuid.UUID(str(company_id)),
                models.PushPreferences.user_id == uuid.UUID(str(user_id)),
            )
            .first()
        )
        return _to_domain(row) if row is not None else None

    async def save(self, preferences: PushPreferences) -> PushPreferences:
        company_id = uuid.UUID(str(preferences.company_id))
        user_id = uuid.UUID(str(preferences.user_id))
        row = (
            self.db.query(models.PushPreferences)
            .filter(
                models.PushPreferences.company_id == company_id,
                models.PushPreferences.user_id == user_id,
            )
            .first()
        )
        if row is None:
            row = models.PushPreferences(id=uuid.uuid4(), company_id=company_id, user_id=user_id)
            self.db.add(row)
        row.push_enabled = preferences.push_enabled
        row.push_work_logs = preferences.push_work_logs
        row.push_broadcasts = preferences.push_broadcasts
        row.quiet_hours = preferences.quiet_hours
        row.consent_at = preferences.consent_at
        row.consent_revoked_at = preferences.consent_revoked_at
        row.updated_at = datetime.now(UTC)
        commit_or_rollback(self.db)
        self.db.refresh(row)
        return _to_domain(row)
