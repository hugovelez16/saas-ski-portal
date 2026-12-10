"""Caso de uso: crear un modulo en el catalogo (solo PA, R-MOD-01)."""

from src.module.application.use_cases.common import MSG_DUPLICATE_CODE_NAME
from src.module.domain.entities.app_module import AppModule
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException


class CreateModuleUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(
        self, code_name: str, name: str, description: str | None = None, is_active: bool = True
    ) -> AppModule:
        if await self.module_repo.get_by_code(code_name) is not None:
            raise BadRequestException(MSG_DUPLICATE_CODE_NAME.format(code_name=code_name))
        return await self.module_repo.add(code_name, name, description, is_active)
