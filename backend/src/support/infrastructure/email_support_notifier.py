"""Notificador de reportes de soporte por correo (adaptador de `SupportNotifierPort`)."""

import email_utils

from src.support.domain.entities.support_report import SupportReport
from src.support.domain.ports.support_notifier_port import SupportNotifierPort


class EmailSupportNotifier(SupportNotifierPort):
    async def notify(self, report: SupportReport, reporter_email: str) -> None:
        await email_utils.send_support_report_email(report, reporter_email)
