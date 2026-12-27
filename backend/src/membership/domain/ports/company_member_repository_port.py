"""
Puerto de Repositorio para CompanyMember.
Contrato abstracto de persistencia; todos los metodos son async.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Set

from src.membership.domain.entities.company_member import CompanyMember


class CompanyMemberRepositoryPort(ABC):
    @abstractmethod
    async def get_membership(
        self, user_id: str, company_id: str, *, for_update: bool = False
    ) -> Optional[CompanyMember]:
        """`for_update=True` bloquea la fila hasta el fin de la transaccion (borrado de membresia)."""
        pass

    @abstractmethod
    async def get_active_membership(self, user_id: str, company_id: str) -> Optional[CompanyMember]:
        """Devuelve la membresia activa para `(user_id, company_id)` o None."""
        pass

    @abstractmethod
    async def list_members_by_company(self, company_id: str, is_active: Optional[bool] = None) -> List[CompanyMember]:
        pass

    @abstractmethod
    async def list_companies_by_user(
        self, user_id: str, is_active: Optional[bool] = None
    ) -> List[CompanyMember]:
        pass

    @abstractmethod
    async def list_manager_company_ids(self, user_id: str) -> Set[str]:
        """Ids de empresas activas donde el usuario tiene membresia activa de manager."""
        pass

    @abstractmethod
    async def save(self, member: CompanyMember, *, commit: bool = True) -> CompanyMember:
        pass

    @abstractmethod
    async def delete(self, user_id: str, company_id: str) -> None:
        pass

    @abstractmethod
    async def reorder(self, company_id: str, user_ids: List[str]) -> None:
        """Fija `sort_order` = posicion en `user_ids` para los miembros de la empresa; ignora los ajenos."""
        pass

    @abstractmethod
    async def count_work_logs(self, user_id: str, company_id: str) -> int:
        pass

    @abstractmethod
    async def release_locks(self) -> None:
        """Cierra la transaccion abierta sin confirmar nada y libera los bloqueos de `get_membership(for_update=True)`."""
