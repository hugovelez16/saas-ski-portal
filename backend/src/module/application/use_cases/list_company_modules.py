"""Caso de uso: modulos efectivos de una empresa (R-MOD-16, R-MOD-17)."""

from src.module.application.use_cases.common import utc_now
from src.module.domain.entities.app_module import AppModule
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort


class ListCompanyModulesUseCase:
    def __init__(self, module_repo: ModuleRepositoryPort):
        self.module_repo = module_repo

    async def execute(self, company_id) -> list[AppModule]:
        """Modulos activos con suscripcion vigente de la empresa indicada; otra empresa no aparece."""
        return await self.module_repo.list_live_modules_for_company(company_id, utc_now())
