"""RedisSupportRateLimiter sobre el doble en memoria de Redis (issue #59).

Limite: 5 reportes por usuario y ventana de 1 hora. Si Redis no responde, el limiter permite
(fail-open) para no bloquear el envio de reportes.
"""

import uuid

import pytest
import redis_config
from src.support.infrastructure.support_rate_limiter import RedisSupportRateLimiter


@pytest.mark.asyncio
async def test_permite_cinco_reportes_y_deniega_el_sexto(fake_redis):
    """Issue #59: 5 intentos permitidos por usuario; el 6.o se deniega."""
    limiter = RedisSupportRateLimiter(limit=5, window_seconds=3600)
    user_id = str(uuid.uuid4())

    results = [await limiter.allow(user_id) for _ in range(6)]

    assert results == [True, True, True, True, True, False]


@pytest.mark.asyncio
async def test_clave_y_ttl_de_la_ventana(fake_redis):
    """Issue #59: la clave es support_report:rate:<user_id> y la ventana es window_seconds."""
    limiter = RedisSupportRateLimiter(limit=5, window_seconds=3600)
    user_id = str(uuid.uuid4())

    await limiter.allow(user_id)

    key = f"support_report:rate:{user_id}"
    assert key in fake_redis.store
    assert fake_redis.ttls.get(key) == 3600


@pytest.mark.asyncio
async def test_agotar_cuota_no_afecta_a_otro_usuario(fake_redis):
    """Issue #59: el contador es por usuario."""
    limiter = RedisSupportRateLimiter(limit=5, window_seconds=3600)
    first_user = str(uuid.uuid4())
    other_user = str(uuid.uuid4())
    for _ in range(5):
        await limiter.allow(first_user)

    assert await limiter.allow(first_user) is False
    assert await limiter.allow(other_user) is True


@pytest.mark.asyncio
async def test_redis_caido_permite_fail_open_con_monkeypatch(monkeypatch):
    """Issue #59: si incr_with_expire devuelve None (Redis caido), el limiter permite."""
    monkeypatch.setattr(redis_config.redis_manager, "incr_with_expire", lambda key, ttl: None)
    limiter = RedisSupportRateLimiter(limit=5, window_seconds=3600)

    results = [await limiter.allow(str(uuid.uuid4())) for _ in range(8)]

    assert results == [True] * 8


@pytest.mark.asyncio
async def test_redis_que_lanza_error_permite_fail_open(fake_redis):
    """Issue #59: un Redis que lanza ConnectionError no bloquea el envio (fail-open)."""
    fake_redis.raise_errors = True
    limiter = RedisSupportRateLimiter(limit=5, window_seconds=3600)

    assert await limiter.allow(str(uuid.uuid4())) is True
