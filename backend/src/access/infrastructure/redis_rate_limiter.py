"""Adaptador del limitador de tasa sobre Redis con ventana fija; cierra con 503 si Redis falla (R-ACC-90, R-ACC-91)."""

import logging
from collections.abc import Callable
from typing import Any

import redis_config

from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.shared.domain.domain_exceptions import RateLimitExceededException, ServiceUnavailableException

logger = logging.getLogger(__name__)

RATE_LIMIT_MESSAGE = "Demasiadas solicitudes. Intentalo mas tarde."
UNAVAILABLE_MESSAGE = "Servicio no disponible temporalmente. Intentalo mas tarde."


class RedisRateLimiter(RateLimiterPort):
    def __init__(self, manager: Any = None, on_down: Callable[[], None] | None = None):
        # Sin gestor explicito se resuelve redis_config.redis_manager en cada llamada.
        self._manager = manager
        # Aviso opcional cuando el conteo falla (#471). Su fallo no cambia la respuesta 503.
        self._on_down = on_down

    def _notify_down(self) -> None:
        if self._on_down is None:
            return
        try:
            self._on_down()
        except Exception:
            logger.error("No se pudo registrar el aviso de Redis caido del limitador de tasa")

    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        manager = self._manager if self._manager is not None else redis_config.redis_manager
        # R-ACC-91: con Redis marcado como caido no se reintenta hasta que expira el backoff, para no esperar el timeout en cada peticion.
        in_backoff = getattr(manager, "_in_backoff", None)
        if in_backoff is not None and in_backoff():
            raise ServiceUnavailableException(UNAVAILABLE_MESSAGE)
        try:
            retry_after = self._count(manager, key, limit, window_seconds)
        except Exception as exc:
            # Solo el tipo de excepcion: el mensaje o la clave podrian contener datos personales.
            logger.error("Error del limitador de tasa sobre Redis (%s)", type(exc).__name__)
            mark_down = getattr(manager, "_mark_down", None)
            if mark_down is not None:
                mark_down()
            self._notify_down()
            raise ServiceUnavailableException(UNAVAILABLE_MESSAGE) from None
        if retry_after is not None:
            raise RateLimitExceededException(RATE_LIMIT_MESSAGE, retry_after=retry_after)

    def _count(self, manager: Any, key: str, limit: int, window_seconds: int) -> int | None:
        """Devuelve los segundos de espera si se supera el limite, o None si el intento se admite."""
        client = manager.client
        if client is None:
            raise RuntimeError("cliente de Redis no inicializado")
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        if count <= limit:
            return None
        ttl = client.ttl(key)
        if ttl < 1:
            # Clave sin caducidad (p. ej. fallo previo): se reaplica la ventana para no bloquear para siempre.
            client.expire(key, window_seconds)
            ttl = window_seconds
        return int(ttl)
