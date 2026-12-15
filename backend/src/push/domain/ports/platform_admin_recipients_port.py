"""Puerto de destinatarios de los avisos de plataforma: administradores de plataforma activos (issue #467)."""

from abc import ABC, abstractmethod


class PlatformAdminRecipientsPort(ABC):
    @abstractmethod
    async def list_active_admin_ids(self) -> list[str]:
        """Ids en texto de los usuarios administradores de plataforma activos."""
