"""Caso de uso: suscribir una empresa a un modulo activo (R-MOD-05, R-MOD-12)."""

from datetime import datetime

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.application.use_cases.common import (
    MSG_COMPANY_NOT_FOUND,
    MSG_DUPLICATE_LIVE_SUBSCRIPTION,
    MSG_INACTIVE_MODULE_SUBSCRIBE,
    MSG_MODULE_NOT_FOUND,
    utc_now,
)
from src.module.domain.entities.module_subscription import LIVE_SUBSCRIPTION_STATUSES, SubscriptionView
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort, ModuleSubscriptionRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException, ConflictException, EntityNotFoundException


class CreateSubscriptionUseCase:
    def __init__(
        self,
        module_repo: ModuleRepositoryPort,
        sub_repo: ModuleSubscriptionRepositoryPort,
        company_repo: CompanyRepositoryPort,
    ):
        self.module_repo = module_repo
        self.sub_repo = sub_repo
        self.company_repo = company_repo

    async def execute(
        self,
        module_id,
        company_id,
        status: str,
        expires_at: datetime | None,
        notes: str | None,
    ) -> SubscriptionView:
        """Orden de comprobacion: modulo existe (404), modulo activo (400), empresa existe (404), sin duplicado vigente."""
        module = await self.module_repo.get_by_id(module_id)
        if module is None:
            raise EntityNotFoundException(MSG_MODULE_NOT_FOUND)
        if not module.is_active:
            raise BadRequestException(MSG_INACTIVE_MODULE_SUBSCRIBE)
        if await self.company_repo.get_by_id(company_id) is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        if status in LIVE_SUBSCRIPTION_STATUSES and await self.sub_repo.exists_live(
            module_id, company_id, utc_now()
        ):
            raise ConflictException(MSG_DUPLICATE_LIVE_SUBSCRIPTION)

        sub = await self.sub_repo.add(module_id, company_id, status, expires_at, notes)
        return await self.sub_repo.get_view(sub.id)
