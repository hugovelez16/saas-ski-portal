"""Caso de uso: dar de alta (o reactivar) una suscripcion Web Push del usuario."""

import uuid
from datetime import UTC, datetime

from src.push.domain.entities.push_subscription import PushSubscription, validate_push_endpoint
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort


class SubscribePushUseCase:
    def __init__(self, repository: PushSubscriptionRepositoryPort):
        self._repository = repository

    async def execute(
        self,
        *,
        user_id: str,
        endpoint: str,
        p256dh: str,
        auth: str,
        user_agent: str | None,
    ) -> str:
        validate_push_endpoint(endpoint)
        sub = PushSubscription(
            id=str(uuid.uuid4()),
            user_id=user_id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            user_agent=user_agent,
            created_at=datetime.now(UTC),
        )
        saved = await self._repository.upsert(sub)
        return saved.id
