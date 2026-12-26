"""Puerto del contador de avisos de abuso de registro por tipo (issue #470). Nunca debe lanzar."""

from abc import ABC, abstractmethod


class AbuseCounterPort(ABC):
    @abstractmethod
    def register(self, kind: str) -> int | None:
        """Cuenta un evento del tipo `kind` en la ventana.

        Devuelve el numero de eventos solo cuando el umbral se alcanza y el aviso puede enviarse (no hay cooldown
        activo); en otro caso devuelve None. Ante un fallo del almacen devuelve None (cierre abierto).
        """
