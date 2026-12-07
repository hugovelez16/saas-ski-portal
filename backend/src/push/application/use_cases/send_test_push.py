"""Caso de uso: enviar una notificacion de prueba a las suscripciones activas del usuario."""

from datetime import UTC, datetime

from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort

# Payload fijo: no contiene datos personales del usuario.
TEST_PAYLOAD = {"title": "Notificacion de prueba", "body": "Notificacion de prueba", "url": "/profile"}


class SendTestPushUseCase:
    def __init__(self, repository: PushSubscriptionRepositoryPort, sender: PushSenderPort):
        self._repository = repository
        self._sender = sender

    async def execute(self, *, user_id: str) -> dict[str, int]:
        sent = 0
        failed = 0
        for sub in await self._repository.list_active_by_user(user_id):
            try:
                await self._sender.send(sub, TEST_PAYLOAD)
            except PushSubscriptionGoneError:
                await self._repository.mark_disabled(sub.id, datetime.now(UTC))
                failed += 1
            except PushSendError:
                failed += 1
            else:
                await self._repository.mark_success(sub.id, datetime.now(UTC))
                sent += 1
        return {"sent": sent, "failed": failed}
