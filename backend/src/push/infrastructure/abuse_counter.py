"""Contador de avisos de abuso sobre Redis (issue #470). Fail-open: si Redis cae, no hay aviso y nada se propaga."""

import logging

import redis_config

from src.push.domain.ports.abuse_counter_port import AbuseCounterPort
from src.push.domain.registration_abuse_policy import (
    ABUSE_COOLDOWN_SECONDS,
    ABUSE_THRESHOLDS,
    ABUSE_WINDOW_SECONDS,
)

logger = logging.getLogger(__name__)


def _count_key(kind: str) -> str:
    return f"abuse:alert:{kind}:count"


def _cooldown_key(kind: str) -> str:
    return f"abuse:alert:{kind}:cooldown"


class RedisAbuseCounter(AbuseCounterPort):
    """Ventana fija de 15 min por tipo y cooldown de 60 min tras cada aviso.

    Lee `redis_config.redis_manager` en cada llamada para respetar el cliente vigente (pruebas y reconexiones).
    """

    def register(self, kind: str) -> int | None:
        threshold = ABUSE_THRESHOLDS.get(kind)
        if threshold is None:
            return None
        manager = redis_config.redis_manager
        count = manager.incr_with_expire(_count_key(kind), ABUSE_WINDOW_SECONDS)
        if count is None or count < threshold:
            return None
        try:
            if manager._in_backoff():
                return None
            acquired = manager.client.set(_cooldown_key(kind), "1", ex=ABUSE_COOLDOWN_SECONDS, nx=True)
        except Exception as exc:
            manager._mark_down()
            # Solo el tipo de excepcion: el mensaje podria contener datos personales.
            logger.error("Error del contador de avisos de abuso sobre Redis (%s)", type(exc).__name__)
            return None
        return count if acquired else None
