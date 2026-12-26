"""Puerto de actividad de altas publicas para la politica de rafagas (issue #469, seccion C)."""

from abc import ABC, abstractmethod
from datetime import datetime


class RegistrationActivityPort(ABC):
    @abstractmethod
    async def count_registrations_since(self, since: datetime) -> int:
        """Altas publicas confirmadas (auditoria user.registered) con created_at >= since."""

    @abstractmethod
    async def summary_sent_since(self, since: datetime) -> bool:
        """True si ya se envio un resumen de altas (aviso pa_user_registered con body de resumen) desde since."""
