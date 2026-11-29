"""Caso de uso: crear un modulo en el catalogo (solo PA, R-MOD-01)."""

from application.use_cases.module.common import MSG_DUPLICATE_CODE_NAME
from domain.entities.app_module import AppModule
from domain.exceptions.domain_exceptions import BadRequestException
from domain.ports.repositories.module_repository_port import ModuleRepositoryPort


class CreateModuleUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(
        self, code_name: str, name: str, description: str | None = None, is_active: bool = True
    ) -> AppModule:
        if await self.module_repo.get_by_code(code_name) is not None:
            raise BadRequestException(MSG_DUPLICATE_CODE_NAME.format(code_name=code_name))
        return await self.module_repo.add(code_name, name, description, is_active)
