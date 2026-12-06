"""Limite de reportes de soporte por usuario sobre Redis (fail-open si Redis no responde)."""

from redis_config import redis_manager

from src.support.domain.ports.support_rate_limiter_port import SupportRateLimiterPort

KEY_PREFIX = "support_report:rate:"


class RedisSupportRateLimiter(SupportRateLimiterPort):
    def __init__(self, limit: int = 5, window_seconds: int = 3600):
        self.limit = limit
        self.window_seconds = window_seconds

    async def allow(self, user_id: str) -> bool:
        count = redis_manager.incr_with_expire(f"{KEY_PREFIX}{user_id}", self.window_seconds)
        if count is None:
            # Redis caido: no se bloquea el envio de reportes.
            return True
        return count <= self.limit
