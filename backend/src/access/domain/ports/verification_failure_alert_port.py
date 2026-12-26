"""Puerto de aviso al PA cuando falla el envio del correo de verificacion o reenvio (issue #471)."""

from abc import ABC, abstractmethod


class VerificationFailureAlertPort(ABC):
    @abstractmethod
    async def notify(self) -> None:
        """Avisa del fallo de envio. Un fallo del aviso no debe cambiar el resultado del flujo; quien llama lo absorbe."""
