"""Puerto de persistencia de los ajustes de avisos por empresa (issue #97)."""

from abc import ABC, abstractmethod

from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings


class NotificationSettingsRepositoryPort(ABC):
    @abstractmethod
    async def get(self, company_id: str) -> CompanyNotificationSettings | None:
        """Ajustes de la empresa, o None si nunca se han guardado (equivale a modo manual)."""

    @abstractmethod
    async def save(self, settings: CompanyNotificationSettings) -> CompanyNotificationSettings:
        """Inserta o actualiza los ajustes y confirma la transaccion."""
