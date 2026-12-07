"""Caso de uso: eliminar una suscripcion Web Push propia."""

from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class UnsubscribePushUseCase:
    def __init__(self, repository: PushSubscriptionRepositoryPort):
        self._repository = repository

    async def execute(self, *, user_id: str, subscription_id: str) -> None:
        """Una suscripcion ajena se trata como inexistente: no se revela si el id existe."""
        deleted = await self._repository.delete_owned(subscription_id, user_id)
        if not deleted:
            raise EntityNotFoundException("Suscripcion push no encontrada")
