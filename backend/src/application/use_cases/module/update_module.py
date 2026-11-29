"""Caso de uso: actualizar un modulo del catalogo (solo PA, R-MOD-02)."""

from application.use_cases.module.common import MODULE_CHANGEABLE_FIELDS, MSG_MODULE_NOT_FOUND
from domain.entities.app_module import AppModule
from domain.exceptions.domain_exceptions import EntityNotFoundException
from domain.ports.repositories.module_repository_port import ModuleRepositoryPort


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
