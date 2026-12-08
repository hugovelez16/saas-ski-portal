"""Puerto para suscribir una empresa nueva a los modulos que se dan de alta por defecto (issue #98, R-MOD-11)."""

from abc import ABC, abstractmethod


class DefaultModuleSubscriberPort(ABC):
    @abstractmethod
    async def subscribe_company(self, company_id: str) -> None:
        """Suscribe la empresa (activa, sin vencimiento) a los modulos por defecto que existan y esten activos.
        Confirma la transaccion. Una suscripcion vigente existente no se duplica."""
