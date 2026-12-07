"""Emisor Web Push con pywebpush (adaptador de `PushSenderPort`).

Las claves VAPID se leen del entorno en cada envio: `VAPID_PRIVATE_KEY` (nunca se imprime ni se registra)
y `VAPID_SUBJECT`. Los errores se traducen a `PushSubscriptionGoneError` (404/410) o `PushSendError`
sin incluir el contenido de la excepcion, que puede arrastrar cabeceras o claves.
"""

import asyncio
import json
import os

from pywebpush import WebPushException, webpush

from src.push.domain.entities.push_subscription import PushSubscription, validate_push_endpoint
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.shared.domain.domain_exceptions import ValidationDomainException

GONE_STATUSES = frozenset({404, 410})


class WebPushSender(PushSenderPort):
    async def send(self, subscription: PushSubscription, payload: dict) -> None:
        private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
        subject = os.environ.get("VAPID_SUBJECT", "").strip()
        if not private_key or not subject:
            raise PushSendError("Web Push no configurado: faltan las claves VAPID")
        await asyncio.to_thread(self._send_sync, subscription, payload, private_key, subject)

    @staticmethod
    def _send_sync(subscription: PushSubscription, payload: dict, private_key: str, subject: str) -> None:
        try:
            validate_push_endpoint(subscription.endpoint)
        except ValidationDomainException:
            raise PushSendError("Endpoint push no valido") from None
        subscription_info = {
            "endpoint": subscription.endpoint,
            "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
        }
        try:
            webpush(
                subscription_info=subscription_info,
                data=json.dumps(payload),
                vapid_private_key=private_key,
                vapid_claims={"sub": subject},
            )
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in GONE_STATUSES:
                raise PushSubscriptionGoneError(str(status)) from None
            raise PushSendError(f"Fallo de envio push (estado {status})") from None
        except Exception:
            raise PushSendError("Fallo de envio push") from None
