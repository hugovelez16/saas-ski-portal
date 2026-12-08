"""Repositorio SQLAlchemy de `company_notification_settings` (adaptador de `NotificationSettingsRepositoryPort`)."""

import uuid

import models
from sqlalchemy.orm import Session

from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


def _to_domain(orm: models.CompanyNotificationSettings) -> CompanyNotificationSettings:
    return CompanyNotificationSettings(
        company_id=str(orm.company_id),
        mode=orm.mode,
        email_fallback=orm.email_fallback,
        templates=dict(orm.templates or {}),
        updated_by=str(orm.updated_by) if orm.updated_by else None,
        updated_at=orm.updated_at,
    )


class SqlAlchemyNotificationSettingsRepository(NotificationSettingsRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def get(self, company_id: str) -> CompanyNotificationSettings | None:
        row = self.db.get(models.CompanyNotificationSettings, uuid.UUID(str(company_id)))
        return _to_domain(row) if row is not None else None

    async def save(self, settings: CompanyNotificationSettings) -> CompanyNotificationSettings:
        cid = uuid.UUID(settings.company_id)
        row = self.db.get(models.CompanyNotificationSettings, cid)
        if row is None:
            row = models.CompanyNotificationSettings(company_id=cid)
            self.db.add(row)
        row.mode = settings.mode
        row.email_fallback = settings.email_fallback
        row.templates = settings.templates
        row.updated_by = uuid.UUID(settings.updated_by) if settings.updated_by else None
        row.updated_at = settings.updated_at
        commit_or_rollback(self.db)
        self.db.refresh(row)
        return _to_domain(row)
