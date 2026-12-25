"""Puerto de email de respaldo para avisos (issue #97, criterio 3; #467 anade la etiqueta del boton)."""

from abc import ABC, abstractmethod

from src.push.domain.entities.notification_event import NotificationEvent
from src.push.domain.notification_policy import WORK_LOG_EMAIL_ACTION_LABEL


class BackupEmailPort(ABC):
    @abstractmethod
    async def send_notification(
        self, user_id: str, event: NotificationEvent, action_label: str = WORK_LOG_EMAIL_ACTION_LABEL
    ) -> None:
        """Envia el aviso por correo al usuario, con `action_label` en el boton. Lanza excepcion si falla."""
