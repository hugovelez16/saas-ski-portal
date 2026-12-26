"""Adaptador de `VerificationFailureAlertPort` que delega en el disparador de avisos operativos (issue #471)."""

from src.access.domain.ports.verification_failure_alert_port import VerificationFailureAlertPort
from src.push.infrastructure.operational_alert_triggers import alert_verification_email_failed


class PushVerificationFailureAlert(VerificationFailureAlertPort):
    async def notify(self) -> None:
        await alert_verification_email_failed()
