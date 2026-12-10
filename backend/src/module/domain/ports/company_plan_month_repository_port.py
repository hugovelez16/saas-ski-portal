"""Puerto de repositorio de los meses del plan de empresa (issue #279)."""

from abc import ABC, abstractmethod
from datetime import date
from typing import Any, List, Optional

from src.module.domain.entities.company_plan_month import CompanyPlanMonth


class CompanyPlanMonthRepositoryPort(ABC):
    @abstractmethod
    async def list_by_company(self, company_id: Any) -> List[CompanyPlanMonth]:
        """Meses de la empresa ordenados por `month` ascendente; una empresa sin meses devuelve lista vacia."""

    @abstractmethod
    async def get(self, company_id: Any, month: date) -> Optional[CompanyPlanMonth]:
        """Mes de la empresa (`month` ya normalizado al dia 1), o None si no existe."""

    @abstractmethod
    async def save(self, plan_month: CompanyPlanMonth) -> CompanyPlanMonth:
        """Inserta o actualiza el mes y confirma la transaccion."""

    async def list_by_month(self, month: date) -> List[CompanyPlanMonth]:
        """Meses activos o inactivos de todas las empresas en `month` (dia 1). Lo usa el informe de uso (#281).

        No abstracto a proposito: una implementacion de prueba del puerto (`test_company_plan_months.py`) no lo
        implementa. Las implementaciones reales lo sobrescriben.
        """
        raise NotImplementedError("list_by_month no implementado en este repositorio")
