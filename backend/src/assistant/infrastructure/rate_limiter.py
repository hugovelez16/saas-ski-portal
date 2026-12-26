"""Limite de peticiones por usuario del asistente sobre el limitador generico de Redis (issue #253, R-ACC-90, R-ACC-91).

Dos ventanas fijas por usuario: minuto (ASSISTANT_RATE_LIMIT_PER_MINUTE, por defecto 10) y dia
(ASSISTANT_RATE_LIMIT_PER_DAY, por defecto 100). Valores ausentes, no numericos o menores que 1 usan el defecto.
"""

import os
from collections.abc import Mapping

from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.infrastructure.redis_rate_limiter import RedisRateLimiter
from src.assistant.domain.rate_limit import AssistantRateLimiterPort
from src.push.infrastructure.operational_alert_triggers import schedule_redis_down_alert

ENV_PER_MINUTE = "ASSISTANT_RATE_LIMIT_PER_MINUTE"
ENV_PER_DAY = "ASSISTANT_RATE_LIMIT_PER_DAY"
DEFAULT_PER_MINUTE = 10
DEFAULT_PER_DAY = 100
MINUTE_WINDOW_SECONDS = 60
DAY_WINDOW_SECONDS = 86400


class AssistantRateLimiter(AssistantRateLimiterPort):
    def __init__(self, limiter: RateLimiterPort, per_minute: int = DEFAULT_PER_MINUTE, per_day: int = DEFAULT_PER_DAY):
        self._limiter = limiter
        self._per_minute = per_minute
        self._per_day = per_day

    def check(self, user_id: str) -> None:
        self._limiter.hit(
            f"assistant:rate:minute:{user_id}",
            limit=self._per_minute,
            window_seconds=MINUTE_WINDOW_SECONDS,
        )
        self._limiter.hit(
            f"assistant:rate:day:{user_id}",
            limit=self._per_day,
            window_seconds=DAY_WINDOW_SECONDS,
        )


def build_assistant_rate_limiter(env: Mapping[str, str] | None = None) -> AssistantRateLimiter:
    """Construye el limitador con los valores de entorno; por defecto lee `os.environ`."""
    valores = os.environ if env is None else env
    return AssistantRateLimiter(
        RedisRateLimiter(on_down=schedule_redis_down_alert),
        per_minute=_leer_limite(valores, ENV_PER_MINUTE, DEFAULT_PER_MINUTE),
        per_day=_leer_limite(valores, ENV_PER_DAY, DEFAULT_PER_DAY),
    )


def _leer_limite(valores: Mapping[str, str], clave: str, defecto: int) -> int:
    try:
        valor = int(valores.get(clave, "").strip())
    except ValueError:
        return defecto
    return valor if valor >= 1 else defecto
