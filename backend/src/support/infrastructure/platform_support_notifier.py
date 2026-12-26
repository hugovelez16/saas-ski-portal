"""Notificador de reportes de soporte a los PA y al buzon SUPPORT_EMAIL (adaptador de `SupportNotifierPort`, #469 E).

Primero programa el correo en background hacia los PA activos con `email_support_reports` no desactivado y hacia
SUPPORT_EMAIL, sin duplicados. Despues encola el aviso push `pa_support_report_created` (sin datos del reporte).
Nunca propaga un fallo: el reporte ya esta guardado cuando se notifica.
"""

import logging
import os

import email_utils
import models
from fastapi import BackgroundTasks
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.domain.entities.notification_event import KIND_PA_SUPPORT_REPORT_CREATED
from src.support.domain.entities.support_report import SupportReport
from src.support.domain.ports.support_notifier_port import SupportNotifierPort

logger = logging.getLogger(__name__)


class PlatformSupportNotifier(SupportNotifierPort):
    def __init__(
        self,
        db: Session,
        enqueue: EnqueuePlatformAdminNotificationUseCase,
        background_tasks: BackgroundTasks,
    ):
        self._db = db
        self._enqueue = enqueue
        self._background_tasks = background_tasks

    async def notify(self, report: SupportReport, reporter_email: str) -> None:
        # Las tareas de fondo corren en serie: el correo se programa antes para no esperar a los reintentos del push.
        recipients = self._email_recipients()
        if recipients:
            self._background_tasks.add_task(_send_support_email, report, reporter_email, recipients)
        else:
            logger.warning("Sin destinatarios para el reporte de soporte %s: no se envia correo", report.id)

        try:
            await self._enqueue.execute(kind=KIND_PA_SUPPORT_REPORT_CREATED)
        except Exception:
            logger.exception("No se pudo encolar el aviso push de reporte de soporte %s", report.id)

    def _email_recipients(self) -> list[str]:
        emails: list[str] = []
        try:
            rows = (
                self._db.query(models.User.email)
                .outerjoin(
                    models.AdminNotificationPreferences,
                    models.AdminNotificationPreferences.user_id == models.User.id,
                )
                .filter(
                    models.User.role == models.UserRole.admin,
                    models.User.is_active.is_(True),
                    or_(
                        models.AdminNotificationPreferences.user_id.is_(None),
                        models.AdminNotificationPreferences.email_support_reports.is_(True),
                    ),
                )
                .order_by(models.User.email.asc())
                .all()
            )
            emails = [email for (email,) in rows if email]
        except Exception:
            logger.exception("No se pudieron leer los destinatarios de soporte de los PA")
            self._db.rollback()
        support_email = os.getenv("SUPPORT_EMAIL", "").strip()
        if support_email:
            emails.append(support_email)
        return list(dict.fromkeys(emails))


async def _send_support_email(report: SupportReport, reporter_email: str, recipients: list[str]) -> None:
    """Tarea de fondo: envia el correo del reporte. Registra los fallos y no los propaga."""
    try:
        await email_utils.send_support_report_email(report, reporter_email, recipients)
    except Exception:
        logger.exception("No se pudo enviar el correo del reporte de soporte %s", report.id)
