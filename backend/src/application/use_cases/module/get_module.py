"""Caso de uso: obtener un modulo del catalogo por id."""

from application.use_cases.module.common import MSG_MODULE_NOT_FOUND
from domain.entities.app_module import AppModule
from domain.exceptions.domain_exceptions import EntityNotFoundException
from domain.ports.repositories.module_repository_port import ModuleRepositoryPort


class GetModuleUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, module_id) -> AppModule:
        module = await self.module_repo.get_by_id(module_id)
        if module is None:
            raise EntityNotFoundException(MSG_MODULE_NOT_FOUND)
        return module
