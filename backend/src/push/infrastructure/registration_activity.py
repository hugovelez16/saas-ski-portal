"""Adaptador de `RegistrationActivityPort` sobre auditoria y avisos de plataforma (issue #469, seccion C)."""

from datetime import datetime

import models
from audit import AuditAction
from sqlalchemy.orm import Session

from src.push.domain.admin_notification_policy import ADMIN_PAYLOADS
from src.push.domain.entities.notification_event import KIND_PA_USER_REGISTERED
from src.push.domain.ports.registration_activity_port import RegistrationActivityPort

_NORMAL_BODY = ADMIN_PAYLOADS[KIND_PA_USER_REGISTERED]["body"]


class SqlAlchemyRegistrationActivity(RegistrationActivityPort):
    def __init__(self, db: Session):
        self.db = db

    async def count_registrations_since(self, since: datetime) -> int:
        return (
            self.db.query(models.AuditLog.id)
            .filter(models.AuditLog.action == AuditAction.USER_REGISTERED, models.AuditLog.created_at >= since)
            .count()
        )

    async def summary_sent_since(self, since: datetime) -> bool:
        summary = (
            self.db.query(models.NotificationEvent.id)
            .filter(
                models.NotificationEvent.kind == KIND_PA_USER_REGISTERED,
                models.NotificationEvent.created_at >= since,
                models.NotificationEvent.body != _NORMAL_BODY,
            )
            .first()
        )
        return summary is not None
