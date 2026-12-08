"""Puerto de acceso al feed iCal (issue #128, seccion 4): resuelve el hash de un token en su alcance.

Implementacion SQLAlchemy en infrastructure. El alcance sale siempre de la fila del token.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class CalendarFeedScope:
    user_id: str
    company_id: str
    company_name: str


class CalendarFeedAccessPort(ABC):
    @abstractmethod
    async def resolve(self, token_hash: str) -> CalendarFeedScope | None:
        """Alcance del token, o None si no hay fila con ese hash o algun eslabon esta inactivo.

        Eslabones: usuario, membresia y empresa. Una empresa suspendida no expone sus turnos.
        """
