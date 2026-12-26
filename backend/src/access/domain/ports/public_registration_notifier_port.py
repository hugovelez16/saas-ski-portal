"""Puerto de aviso al PA tras un alta publica confirmada (issue #469, seccion D)."""

from abc import ABC, abstractmethod


class PublicRegistrationNotifierPort(ABC):
    @abstractmethod
    async def notify(self) -> None:
        """Avisa de la alta ya confirmada. Un fallo no debe impedir completar el alta; quien llama lo absorbe."""
