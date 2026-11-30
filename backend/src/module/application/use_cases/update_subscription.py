"""Caso de uso: cambiar estado, vencimiento o notas de una suscripcion (R-MOD-05, R-MOD-08, R-MOD-12)."""

from src.module.application.use_cases.common import (
    MSG_DUPLICATE_LIVE_SUBSCRIPTION,
    MSG_INACTIVE_MODULE_ACTIVATE,
    MSG_SUBSCRIPTION_NOT_FOUND,
    SUBSCRIPTION_CHANGEABLE_FIELDS,
    utc_now,
)
from src.module.domain.entities.module_subscription import LIVE_SUBSCRIPTION_STATUSES, SubscriptionView
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort, ModuleSubscriptionRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException, ConflictException, EntityNotFoundException


class UpdateSubscriptionUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort, sub_repo: ModuleSubscriptionRepositoryPort):
        self.module_repo = module_repo
        self.sub_repo = sub_repo

    async def execute(self, sub_id, changes: dict) -> SubscriptionView:
        """`changes` solo lleva los campos enviados (exclude_unset)."""
        sub = await self.sub_repo.get_by_id(sub_id)
        if sub is None:
            raise EntityNotFoundException(MSG_SUBSCRIPTION_NOT_FOUND)

        new_status = changes.get("status")
        if new_status in LIVE_SUBSCRIPTION_STATUSES:
            module = await self.module_repo.get_by_id(sub.module_id)
            if module is None or not module.is_active:
                raise BadRequestException(MSG_INACTIVE_MODULE_ACTIVATE)
            if new_status != sub.status and await self.sub_repo.exists_live(
                sub.module_id, sub.company_id, utc_now(), exclude_id=sub.id
            ):
                raise ConflictException(MSG_DUPLICATE_LIVE_SUBSCRIPTION)

        for key, value in changes.items():
            if key in SUBSCRIPTION_CHANGEABLE_FIELDS:
                setattr(sub, key, value)
        saved = await self.sub_repo.save(sub)
        return await self.sub_repo.get_view(saved.id)
