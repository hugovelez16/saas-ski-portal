"""Caso de uso: listar las suscripciones Web Push del usuario."""

from src.push.domain.entities.push_subscription import PushSubscription
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort


class ListPushSubscriptionsUseCase:
    def __init__(self, repository: PushSubscriptionRepositoryPort):
        self._repository = repository

    async def execute(self, *, user_id: str) -> list[PushSubscription]:
        return await self._repository.list_by_user(user_id)
