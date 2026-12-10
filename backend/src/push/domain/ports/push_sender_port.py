"""Puerto de envio de notificaciones Web Push.

Los adaptadores traducen cualquier fallo a `PushSubscriptionGoneError` (404/410: la suscripcion ya no
existe en el servicio push) o `PushSendError` (cualquier otro fallo). No deben incluir en el mensaje
claves ni el contenido de la respuesta.
"""

from abc import ABC, abstractmethod

from src.push.domain.entities.push_subscription import PushSubscription


class PushSendError(Exception):
    """Fallo al enviar una notificacion push; la suscripcion sigue siendo valida."""


class PushSubscriptionGoneError(PushSendError):
    """El servicio push responde 404 o 410: la suscripcion debe deshabilitarse."""


class PushSenderPort(ABC):
    @abstractmethod
    async def send(self, subscription: PushSubscription, payload: dict) -> None:
        """Envia `payload` a la suscripcion. Lanza `PushSendError` (o su subclase) si falla."""
