"""Caso de uso: listar el catalogo de modulos (R-MOD-06)."""

from src.module.domain.entities.app_module import AppModule
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort


class ListModulesUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, include_inactive: bool = False) -> list[AppModule]:
        """La decision de incluir inactivos la toma el router segun el actor (solo PA actuando)."""
        return await self.module_repo.list_modules(include_inactive=include_inactive)
