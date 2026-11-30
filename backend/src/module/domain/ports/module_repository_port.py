"""
Puertos de repositorio para modulos del catalogo y suscripciones de empresa (#229).
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, List, Optional

from src.module.domain.entities.app_module import AppModule
from src.module.domain.entities.module_subscription import ModuleSubscription, SubscriptionView


class ModuleRepositoryPort(ABC):
    @abstractmethod
    async def list_modules(self, include_inactive: bool = False) -> List[AppModule]:
        """Catalogo ordenado por nombre; sin `include_inactive` solo los activos."""

    @abstractmethod
    async def get_by_id(self, module_id: Any) -> Optional[AppModule]:
        """Modulo por id; un id no valido devuelve None."""

    @abstractmethod
    async def get_by_code(self, code_name: str) -> Optional[AppModule]:
        pass

    @abstractmethod
    async def add(self, code_name: str, name: str, description: Optional[str], is_active: bool) -> AppModule:
        """Crea un modulo y confirma la transaccion."""

    @abstractmethod
    async def save(self, module: AppModule) -> AppModule:
        """Persiste nombre, descripcion y is_active; confirma la transaccion."""

    @abstractmethod
    async def list_live_modules_for_company(self, company_id: Any, now: datetime) -> List[AppModule]:
        """Modulos activos con suscripcion vigente de la empresa, sin duplicados."""

    @abstractmethod
    def company_has_live_module_sync(self, company_id: Any, code_name: str, now: datetime) -> bool:
        """Guardia de acceso (R-MOD-11, R-MOD-13): empresa activa y modulo activo con suscripcion vigente."""


class ModuleSubscriptionRepositoryPort(ABC):
    @abstractmethod
    async def get_by_id(self, sub_id: Any) -> Optional[ModuleSubscription]:
        """Suscripcion por id; un id no valido devuelve None."""

    @abstractmethod
    async def list_views(self, company_id: Any = None, module_id: Any = None) -> List[SubscriptionView]:
        """Suscripciones filtradas por empresa y/o modulo, mas recientes primero, con modulo y empresa."""

    @abstractmethod
    async def exists_live(self, module_id: Any, company_id: Any, now: datetime, exclude_id: Any = None) -> bool:
        """Hay otra suscripcion vigente del mismo modulo y empresa (R-MOD-12)."""

    @abstractmethod
    async def add(
        self,
        module_id: Any,
        company_id: Any,
        status: str,
        expires_at: Optional[datetime],
        notes: Optional[str],
    ) -> ModuleSubscription:
        """Crea una suscripcion y confirma la transaccion."""

    @abstractmethod
    async def save(self, subscription: ModuleSubscription) -> ModuleSubscription:
        """Persiste estado, expires_at y notas; confirma la transaccion."""

    @abstractmethod
    async def get_view(self, sub_id: Any) -> Optional[SubscriptionView]:
        """Suscripcion con modulo y empresa embebidos; None si no existe."""
