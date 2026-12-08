"""Esquemas de v2 de los ajustes de avisos de turno por empresa, en snake_case (ADR-0008). Issue #97."""

from datetime import datetime
from typing import Literal

from pydantic import Field
from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings

from routers.v2.base_schemas import V2Model


class NotificationTemplate(V2Model):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=500)


class NotificationTemplates(V2Model):
    work_log_assigned: NotificationTemplate
    work_log_changed: NotificationTemplate
    work_log_cancelled: NotificationTemplate


class NotificationSettingsIn(V2Model):
    mode: Literal["automatico", "manual"]
    email_fallback: bool
    templates: NotificationTemplates


class NotificationSettingsOut(V2Model):
    mode: str
    email_fallback: bool
    templates: NotificationTemplates
    updated_at: datetime | None = None


def notification_settings_out(settings: CompanyNotificationSettings) -> NotificationSettingsOut:
    return NotificationSettingsOut(
        mode=settings.mode,
        email_fallback=settings.email_fallback,
        templates=NotificationTemplates(**settings.templates),
        updated_at=settings.updated_at,
    )
