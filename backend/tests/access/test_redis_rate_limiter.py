"""Pruebas unitarias del limitador de tasa sobre Redis (issue #201, anti-abuso del registro publico)."""

from types import SimpleNamespace

import pytest
import redis_config
from src.access.infrastructure.redis_rate_limiter import RedisRateLimiter
from src.shared.domain.domain_exceptions import RateLimitExceededException, ServiceUnavailableException

from tests.fakes import FakeRedisClient

LIMIT = 3
WINDOW = 60


def _limiter(client) -> RedisRateLimiter:
    """Limitador con un gestor de Redis de prueba que expone `client`."""
    return RedisRateLimiter(manager=SimpleNamespace(client=client))


def test_allows_up_to_limit_hits_and_rejects_the_next_one(fake_redis):
    """R-ACC-90: hasta `limit` intentos pasan; el intento limit+1 lanza RateLimitExceededException."""
    limiter = _limiter(fake_redis)
    key = "abuse:test:limit-basic"

    for _ in range(LIMIT):
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    assert exc_info.value.retry_after == WINDOW


def test_rejected_hits_keep_raising_until_window_expires(fake_redis):
    """R-ACC-90: una vez superado el limite, cada intento adicional sigue bloqueado."""
    limiter = _limiter(fake_redis)
    key = "abuse:test:still-blocked"
    for _ in range(LIMIT):
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    for _ in range(2):
        with pytest.raises(RateLimitExceededException):
            limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)


def test_different_keys_do_not_share_counters(fake_redis):
    """R-ACC-90: contadores de claves distintas (p. ej. register y resend) son independientes."""
    limiter = _limiter(fake_redis)
    register_key = "abuse:register:email:aaaa"
    resend_key = "abuse:resend:email:aaaa"

    for _ in range(LIMIT):
        limiter.hit(register_key, limit=LIMIT, window_seconds=WINDOW)

    # La clave de register agotada no debe afectar a la de resend.
    limiter.hit(resend_key, limit=LIMIT, window_seconds=WINDOW)

    with pytest.raises(RateLimitExceededException):
        limiter.hit(register_key, limit=LIMIT, window_seconds=WINDOW)


def test_ttl_is_set_only_on_first_hit(fake_redis, monkeypatch):
    """R-ACC-90: la ventana se fija en el primer intento; los siguientes no reinician el TTL."""
    calls: list[tuple[str, int]] = []
    original_expire = fake_redis.expire

    def _tracked_expire(key, seconds):
        calls.append((key, seconds))
        return original_expire(key, seconds)

    monkeypatch.setattr(fake_redis, "expire", _tracked_expire)
    limiter = _limiter(fake_redis)
    key = "abuse:test:ttl-first-hit"

    limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)
    assert fake_redis.ttl(key) == WINDOW
    limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)
    limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    assert calls == [(key, WINDOW)]
    assert fake_redis.ttl(key) == WINDOW


def test_key_without_ttl_gets_window_reapplied_and_retry_after_is_window(fake_redis):
    """R-ACC-90: si la clave existe sin TTL, se reaplica EXPIRE y retry_after usa la ventana."""
    key = "abuse:test:no-ttl"
    fake_redis.store[key] = str(LIMIT)  # contador ya agotado y sin caducidad
    limiter = _limiter(fake_redis)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    assert fake_redis.ttl(key) == WINDOW
    assert exc_info.value.retry_after == WINDOW


def test_retry_after_is_positive_integer_not_above_window(fake_redis):
    """R-ACC-90: Retry-After es un entero > 0 y <= ventana."""
    limiter = _limiter(fake_redis)
    key = "abuse:test:retry-type"
    for _ in range(LIMIT):
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    retry_after = exc_info.value.retry_after
    assert isinstance(retry_after, int)
    assert 0 < retry_after <= WINDOW


def test_redis_down_raises_service_unavailable(fake_redis):
    """R-ACC-91: Redis caido lanza ServiceUnavailableException (el caller responde 503)."""
    limiter = _limiter(FakeRedisClient(raise_errors=True))

    with pytest.raises(ServiceUnavailableException):
        limiter.hit("abuse:test:redis-down", limit=LIMIT, window_seconds=WINDOW)


def test_any_redis_error_raises_service_unavailable(fake_redis):
    """R-ACC-91: cualquier excepcion del cliente se traduce a ServiceUnavailableException."""

    class _BrokenClient:
        def incr(self, key):
            raise RuntimeError("fallo inesperado del cliente (fake)")

    limiter = _limiter(_BrokenClient())

    with pytest.raises(ServiceUnavailableException):
        limiter.hit("abuse:test:broken-client", limit=LIMIT, window_seconds=WINDOW)


def test_redis_failure_opens_backoff_and_skips_client_until_expiry(fake_redis):
    """R-ACC-91: tras un fallo de Redis el limitador responde 503 sin tocar el cliente durante el backoff."""
    manager = redis_config.redis_manager
    manager._client = FakeRedisClient(raise_errors=True)
    manager._down_until = 0.0
    limiter = RedisRateLimiter()
    key = "abuse:test:backoff"

    with pytest.raises(ServiceUnavailableException):
        limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)
    assert manager._in_backoff() is True

    healthy = FakeRedisClient()
    manager._client = healthy
    try:
        with pytest.raises(ServiceUnavailableException):
            limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)
        assert healthy.store == {}
    finally:
        manager._client = fake_redis
        manager._down_until = 0.0


def test_missing_client_raises_service_unavailable(fake_redis):
    """R-ACC-91: sin cliente de Redis disponible se lanza ServiceUnavailableException."""
    limiter = _limiter(None)

    with pytest.raises(ServiceUnavailableException):
        limiter.hit("abuse:test:no-client", limit=LIMIT, window_seconds=WINDOW)


def test_default_constructor_uses_global_redis_manager(fake_redis):
    """R-ACC-91: sin argumento usa redis_config.redis_manager (cliente de la suite)."""
    limiter = RedisRateLimiter()
    key = "abuse:test:default-manager"

    limiter.hit(key, limit=LIMIT, window_seconds=WINDOW)

    assert redis_config.redis_manager.client is fake_redis
    assert fake_redis.store.get(key) == "1"
