"""Avisos agrupados al PA por abuso de registro, verificacion y reenvio (issue #470).

Reglas: docs/producto/notificaciones-administrador.md (#470, fase 2 / I-04): ventana de 15 min, cooldown de 60 min en
Redis y fail-open si Redis cae. Umbrales de R-ACC-92 (dominio desechable), R-ACC-90 (limite 429) y R-ACC-85
(verificacion fallida). Estas pruebas cubren la politica, el contador en Redis y el caso de uso; el cableado HTTP
esta en tests/routers/v2/test_register_abuse_alerts.py.
"""

import secrets

import pytest
import redis
from src.push.application.use_cases.notify_registration_abuse import NotifyRegistrationAbuseUseCase
from src.push.domain.admin_notification_policy import ADMIN_PAYLOADS
from src.push.domain.entities.notification_event import (
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
)
from src.push.domain.registration_abuse_policy import (
    ABUSE_COOLDOWN_SECONDS,
    ABUSE_THRESHOLDS,
    ABUSE_WINDOW_SECONDS,
)
from src.push.infrastructure.abuse_counter import RedisAbuseCounter

ALERT_KINDS = (KIND_PA_REGISTER_DISPOSABLE_BLOCKED, KIND_PA_REGISTER_RATE_LIMITED, KIND_PA_VERIFY_EMAIL_ABUSE)


def _tag() -> str:
    return secrets.token_hex(4)


def _count_key(kind: str) -> str:
    return f"abuse:alert:{kind}:count"


def _cooldown_key(kind: str) -> str:
    return f"abuse:alert:{kind}:cooldown"


# --- Politica (sin I/O) -------------------------------------------------------------------------------------------


def test_policy_window_and_cooldown_match_the_design():
    """#470 (I-04): ventana de 15 min para contar y cooldown de 60 min por tipo de aviso."""
    assert ABUSE_WINDOW_SECONDS == 900
    assert ABUSE_COOLDOWN_SECONDS == 3600


def test_policy_thresholds_match_the_design():
    """#470 (I-04): umbrales N >= 5 (dominio desechable, R-ACC-92), N >= 3 (429, R-ACC-90), N >= 15 (verificacion, R-ACC-85)."""
    assert ABUSE_THRESHOLDS == {
        KIND_PA_REGISTER_DISPOSABLE_BLOCKED: 5,
        KIND_PA_REGISTER_RATE_LIMITED: 3,
        KIND_PA_VERIFY_EMAIL_ABUSE: 15,
    }


@pytest.mark.parametrize("kind", ALERT_KINDS)
def test_policy_payload_has_count_placeholder_and_audit_url(kind):
    """#470 (I-04): cada aviso de abuso lleva {n} en el cuerpo y enlaza a /admin/audit-logs."""
    payload = ADMIN_PAYLOADS[kind]
    assert "{n}" in payload["body"]
    assert payload["url"] == "/admin/audit-logs"


# --- Contador en Redis --------------------------------------------------------------------------------------------


def test_counter_returns_none_below_threshold_and_count_at_threshold():
    """#470 (I-04): el contador devuelve None por debajo del umbral y el numero exacto al alcanzarlo (R-ACC-92)."""
    counter = RedisAbuseCounter()
    kind = KIND_PA_REGISTER_DISPOSABLE_BLOCKED

    results = [counter.register(kind) for _ in range(4)]
    assert results == [None, None, None, None]

    assert counter.register(kind) == 5


def test_counter_sets_window_ttl_and_cooldown_ttl_when_alerting(fake_redis):
    """#470 (I-04): la clave de contador caduca a los 900 s y la de cooldown a los 3600 s."""
    counter = RedisAbuseCounter()
    kind = KIND_PA_REGISTER_RATE_LIMITED

    for _ in range(2):
        counter.register(kind)
    assert counter.register(kind) == 3

    assert fake_redis.ttl(_count_key(kind)) == ABUSE_WINDOW_SECONDS
    assert fake_redis.ttl(_cooldown_key(kind)) == ABUSE_COOLDOWN_SECONDS


def test_counter_does_not_alert_again_while_cooldown_is_held():
    """#470 (I-04): con el cooldown activo, peticiones por encima del umbral no devuelven contador."""
    counter = RedisAbuseCounter()
    kind = KIND_PA_VERIFY_EMAIL_ABUSE

    for _ in range(14):
        counter.register(kind)
    assert counter.register(kind) == 15

    assert counter.register(kind) is None
    assert counter.register(kind) is None


def test_counter_alerts_again_after_cooldown_expires(fake_redis):
    """#470 (I-04): caducado el cooldown y con el contador sobre el umbral, vuelve a devolver el contador."""
    counter = RedisAbuseCounter()
    kind = KIND_PA_REGISTER_DISPOSABLE_BLOCKED
    for _ in range(5):
        counter.register(kind)

    fake_redis.delete(_cooldown_key(kind))

    assert counter.register(kind) == 6


def test_counter_keeps_kinds_separated(fake_redis):
    """#470 (I-04): cada tipo de aviso tiene su propio contador y su propio cooldown."""
    counter = RedisAbuseCounter()
    for _ in range(4):
        counter.register(KIND_PA_REGISTER_DISPOSABLE_BLOCKED)

    assert counter.register(KIND_PA_REGISTER_RATE_LIMITED) is None
    assert counter.register(KIND_PA_REGISTER_DISPOSABLE_BLOCKED) == 5
    assert _cooldown_key(KIND_PA_REGISTER_RATE_LIMITED) not in fake_redis.store


def test_counter_fails_open_when_redis_raises_connection_error(fake_redis):
    """#470 (fail-open) y R-ACC-91: si Redis cae, el contador devuelve None y no lanza."""
    fake_redis.raise_errors = True

    assert RedisAbuseCounter().register(KIND_PA_REGISTER_DISPOSABLE_BLOCKED) is None


class _ExplodingClient:
    """Cliente que falla con un error distinto de conexion: el contador tampoco debe propagarlo."""

    def incr(self, key):
        raise RuntimeError("fallo inesperado (fake)")

    def get(self, key):
        raise RuntimeError("fallo inesperado (fake)")

    def set(self, *args, **kwargs):
        raise redis.ConnectionError("fallo inesperado (fake)")

    def expire(self, *args, **kwargs):
        raise RuntimeError("fallo inesperado (fake)")


def test_counter_never_raises_on_unexpected_client_errors(fake_redis, monkeypatch):
    """#470 (fail-open): cualquier excepcion del cliente de Redis se traga y devuelve None."""
    import redis_config

    monkeypatch.setattr(redis_config.redis_manager, "_client", _ExplodingClient())

    assert RedisAbuseCounter().register(KIND_PA_VERIFY_EMAIL_ABUSE) is None


# --- Caso de uso -------------------------------------------------------------------------------------------------


class _FakeCounter:
    def __init__(self, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.kinds: list[str] = []

    def register(self, kind: str) -> int | None:
        self.kinds.append(kind)
        if self.error is not None:
            raise self.error
        return self.result


class _FakeEnqueue:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls: list[dict] = []

    async def execute(self, *, kind: str, count: int | None = None, created_by: str | None = None):
        self.calls.append({"kind": kind, "count": count})
        if self.error is not None:
            raise self.error
        return []


async def test_use_case_does_not_enqueue_when_counter_returns_none():
    """#470 (I-04): por debajo del umbral o en cooldown no se encola ningun aviso."""
    enqueue = _FakeEnqueue()
    use_case = NotifyRegistrationAbuseUseCase(counter=_FakeCounter(result=None), enqueue=enqueue)

    await use_case.execute(KIND_PA_REGISTER_RATE_LIMITED)

    assert enqueue.calls == []


async def test_use_case_enqueues_kind_and_count_when_threshold_is_reached():
    """#470 (I-04): con contador devuelto, encola el tipo y el numero exacto como count."""
    counter = _FakeCounter(result=5)
    enqueue = _FakeEnqueue()
    use_case = NotifyRegistrationAbuseUseCase(counter=counter, enqueue=enqueue)

    await use_case.execute(KIND_PA_REGISTER_DISPOSABLE_BLOCKED)

    assert counter.kinds == [KIND_PA_REGISTER_DISPOSABLE_BLOCKED]
    assert enqueue.calls == [{"kind": KIND_PA_REGISTER_DISPOSABLE_BLOCKED, "count": 5}]


async def test_use_case_never_raises_when_counter_fails():
    """#470 (fail-open): un fallo del contador no llega a la peticion de registro."""
    enqueue = _FakeEnqueue()
    use_case = NotifyRegistrationAbuseUseCase(
        counter=_FakeCounter(error=redis.ConnectionError("caido (fake)")), enqueue=enqueue
    )

    await use_case.execute(KIND_PA_VERIFY_EMAIL_ABUSE)

    assert enqueue.calls == []


async def test_use_case_never_raises_when_enqueue_fails():
    """#470 (fail-open): un fallo al encolar tampoco se propaga al flujo HTTP."""
    use_case = NotifyRegistrationAbuseUseCase(
        counter=_FakeCounter(result=3), enqueue=_FakeEnqueue(error=RuntimeError("cola caida (fake)"))
    )

    await use_case.execute(KIND_PA_REGISTER_RATE_LIMITED)
