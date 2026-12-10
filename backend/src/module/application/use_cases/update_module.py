"""Caso de uso: actualizar un modulo del catalogo (solo PA, R-MOD-02)."""

from src.module.application.use_cases.common import MODULE_CHANGEABLE_FIELDS, MSG_MODULE_NOT_FOUND
from src.module.domain.entities.app_module import AppModule
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class UpdateModuleUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, module_id, changes: dict) -> AppModule:
        """`changes` solo lleva los campos enviados (exclude_unset)."""
        module = await self.module_repo.get_by_id(module_id)
        if module is None:
            raise EntityNotFoundException(MSG_MODULE_NOT_FOUND)
        for key, value in changes.items():
            if key in MODULE_CHANGEABLE_FIELDS:
                setattr(module, key, value)
        return await self.module_repo.save(module)
