"""Puerto de limitacion de tasa por clave (issue #201; reutilizable en #93)."""

from abc import ABC, abstractmethod


class RateLimiterPort(ABC):
    @abstractmethod
    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        """Cuenta un intento en una ventana fija.

        Lanza RateLimitExceededException con `retry_after` si el intento supera `limit` dentro de la ventana.
        Lanza ServiceUnavailableException si el almacen no responde (cierre seguro: no se admite la peticion).
        """
