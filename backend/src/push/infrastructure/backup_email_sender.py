"""Emisor del email de respaldo de avisos de turno (adaptador de `BackupEmailPort`, issue #97)."""

import uuid

import email_utils
import models
from sqlalchemy.orm import Session

from src.push.domain.entities.notification_event import NotificationEvent
from src.push.domain.ports.backup_email_port import BackupEmailPort


class EmailBackupSender(BackupEmailPort):
    def __init__(self, db: Session):
        self.db = db

    async def send_notification(self, user_id: str, event: NotificationEvent) -> None:
        user = self.db.get(models.User, uuid.UUID(str(user_id)))
        if user is None or not user.email:
            raise ValueError("El destinatario del aviso no tiene email")
        await email_utils.send_work_log_notification_email(user.email, event.title, event.body, event.url)
