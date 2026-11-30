"""
Puerto de Repositorio para Company.
Contratos abstractos de persistencia; todos los metodos son async.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from src.company.domain.entities.company import Company


class CompanyRepositoryPort(ABC):
    @abstractmethod
    async def get_by_id(self, company_id: str) -> Optional[Company]:
        pass

    @abstractmethod
    async def get_by_name(self, name: str) -> Optional[Company]:
        pass

    @abstractmethod
    async def list_companies(self, *, skip: int = 0, limit: int = 100) -> List[Company]:
        pass

    @abstractmethod
    async def count_companies(self) -> int:
        pass

    @abstractmethod
    async def save(self, company: Company, *, commit: bool = True) -> Company:
        pass

    @abstractmethod
    async def delete(self, company_id: str) -> None:
        pass

    @abstractmethod
    async def count_dependencies(self, company_id: str) -> Dict[str, int]:
        """Devuelve las claves: members, work_logs, subscriptions."""
        pass

    @abstractmethod
    async def count_work_logs_by_types(self, company_id: str, shift_types: List[str]) -> Dict[str, int]:
        """Devuelve el numero de turnos registrados por cada tipo indicado en `shift_types`."""
        pass

    @abstractmethod
    async def count_member_rates_by_types(self, company_id: str, shift_types: List[str]) -> Dict[str, int]:
        """Devuelve cuantos miembros tienen tarifa definida para cada tipo en `shift_types`."""
        pass

    @abstractmethod
    async def remove_shift_types_from_rates(self, company_id: str, shift_types: List[str]) -> None:
        """Elimina las claves de `shift_types` de `rates_config` en todos los miembros de la empresa."""
        pass
