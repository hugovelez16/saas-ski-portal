"""Caso de uso: listar suscripciones de empresa con modulo y empresa embebidos (R-MOD-10)."""

from src.module.domain.entities.module_subscription import SubscriptionView
from src.module.domain.ports.module_repository_port import ModuleSubscriptionRepositoryPort


class ListSubscriptionsUseCase:
    def __init__(self, sub_repo: ModuleSubscriptionRepositoryPort):
        self.sub_repo = sub_repo

    async def execute(self, company_id=None, module_id=None) -> list[SubscriptionView]:
        """Filtros opcionales; el router fuerza la empresa en el caso de un manager (aislamiento)."""
        return await self.sub_repo.list_views(company_id=company_id, module_id=module_id)
