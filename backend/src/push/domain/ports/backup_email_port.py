"""Puerto de email de respaldo para avisos de turno (issue #97, criterio 3)."""

from abc import ABC, abstractmethod

from src.push.domain.entities.notification_event import NotificationEvent


class BackupEmailPort(ABC):
    @abstractmethod
    async def send_notification(self, user_id: str, event: NotificationEvent) -> None:
        """Envia el aviso por correo al usuario. Lanza excepcion si el envio falla."""
