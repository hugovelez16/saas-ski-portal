"""Caso de uso: obtener un modulo del catalogo por id."""

from src.module.application.use_cases.common import MSG_MODULE_NOT_FOUND
from src.module.domain.entities.app_module import AppModule
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException


class GetModuleUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, module_id) -> AppModule:
        module = await self.module_repo.get_by_id(module_id)
        if module is None:
            raise EntityNotFoundException(MSG_MODULE_NOT_FOUND)
        return module
