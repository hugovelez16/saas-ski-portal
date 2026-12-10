"""Puerto de limite de peticiones por usuario del asistente (issue #253, R-ACC-90)."""

from abc import ABC, abstractmethod


class AssistantRateLimiterPort(ABC):
    @abstractmethod
    def check(self, user_id: str) -> None:
        """Cuenta una peticion del usuario al asistente.

        Lanza RateLimitExceededException con `retry_after` si supera el limite por minuto o por dia.
        Lanza ServiceUnavailableException si el almacen de contadores no responde (cierre seguro, R-ACC-91).
        """
