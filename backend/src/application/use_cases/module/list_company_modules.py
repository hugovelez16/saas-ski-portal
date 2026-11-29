"""Caso de uso: modulos efectivos de una empresa (R-MOD-16, R-MOD-17)."""

from application.use_cases.module.common import utc_now
from domain.entities.app_module import AppModule
from domain.ports.repositories.module_repository_port import ModuleRepositoryPort


class ListCompanyModulesUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, company_id) -> list[AppModule]:
        """Modulos activos con suscripcion vigente de la empresa indicada; otra empresa no aparece."""
        return await self.module_repo.list_live_modules_for_company(company_id, utc_now())
