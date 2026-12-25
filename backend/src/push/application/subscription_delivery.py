"""Envio de un aviso a una suscripcion push con reintentos (issue #97), compartido por empresa y plataforma (#467).

Un 404/410 da de baja la suscripcion sin reintento; otro fallo reintenta hasta MAX_ATTEMPTS.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from src.push.domain.entities.notification_event import NotificationEvent
from src.push.domain.notification_policy import MAX_ATTEMPTS, RETRY_BASE_SECONDS
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort

DELIVERED = "delivered"
GONE = "gone"
FAILED = "failed"


async def send_to_subscription(
    *,
    event: NotificationEvent,
    sub: Any,
    sender: PushSenderPort,
    subscriptions: PushSubscriptionRepositoryPort,
    events: NotificationEventRepositoryPort,
    now: Callable[[], datetime],
    sleep: Callable[[float], Awaitable[Any]],
) -> str:
    """Devuelve DELIVERED, GONE (suscripcion dada de baja) o FAILED (agotados los reintentos)."""
    payload = {"title": event.title, "body": event.body, "url": event.url}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            await sender.send(sub, payload)
        except PushSubscriptionGoneError:
            await subscriptions.mark_disabled(sub.id, now())
            return GONE
        except PushSendError:
            await events.increment_attempts(event.id)
            if attempt < MAX_ATTEMPTS:
                await sleep(RETRY_BASE_SECONDS * attempt)
        else:
            await subscriptions.mark_success(sub.id, now())
            return DELIVERED
    return FAILED
