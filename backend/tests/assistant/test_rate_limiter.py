"""Pruebas del limite de peticiones por usuario del asistente (issue #253).

El limitador de dominio se reutiliza sobre Redis (R-ACC-90 ventana fija, R-ACC-91 cierre seguro con 503).
Dos ventanas por usuario: minuto (ASSISTANT_RATE_LIMIT_PER_MINUTE, def 10) y dia (ASSISTANT_RATE_LIMIT_PER_DAY, def 100).
"""

import uuid
from types import SimpleNamespace

import pytest
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.infrastructure.redis_rate_limiter import RedisRateLimiter
from src.assistant.domain.rate_limit import AssistantRateLimiterPort
from src.assistant.infrastructure.rate_limiter import AssistantRateLimiter, build_assistant_rate_limiter
from src.shared.domain.domain_exceptions import RateLimitExceededException, ServiceUnavailableException

from tests.fakes import FakeRedisClient

MINUTE_WINDOW = 60
DAY_WINDOW = 86400
ENV_MINUTE = "ASSISTANT_RATE_LIMIT_PER_MINUTE"
ENV_DAY = "ASSISTANT_RATE_LIMIT_PER_DAY"


def _user_id() -> str:
    """Identificador de usuario generado en cada prueba."""
    return str(uuid.uuid4())


def _limiter(client, per_minute: int = 3, per_day: int = 100) -> AssistantRateLimiter:
    """Limitador del asistente sobre un gestor de Redis de prueba que expone `client`."""
    return AssistantRateLimiter(
        RedisRateLimiter(manager=SimpleNamespace(client=client)),
        per_minute=per_minute,
        per_day=per_day,
    )


def _expirar(client, key: str) -> None:
    """Simula la caducidad de la ventana: Redis elimina la clave al agotarse su TTL."""
    client.store.pop(key, None)
    client.ttls.pop(key, None)


class _RegistroLimitador(RateLimiterPort):
    """Doble del limitador generico: registra cada `hit` sin contar nada."""

    def __init__(self):
        self.llamadas: list[tuple[str, int, int]] = []

    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        self.llamadas.append((key, limit, window_seconds))


# #253: el limitador del asistente es una implementacion del puerto de dominio
def test_limitador_implementa_el_puerto_de_dominio():
    assert issubclass(AssistantRateLimiter, AssistantRateLimiterPort)


# #253 (R-ACC-90): check cuenta en dos claves por usuario con las ventanas de minuto y de dia
def test_check_cuenta_minuto_y_dia_con_claves_y_ventanas_del_diseno():
    registro = _RegistroLimitador()
    limiter = AssistantRateLimiter(registro, per_minute=10, per_day=100)
    uid = _user_id()

    limiter.check(uid)

    assert registro.llamadas == [
        (f"assistant:rate:minute:{uid}", 10, MINUTE_WINDOW),
        (f"assistant:rate:day:{uid}", 100, DAY_WINDOW),
    ]


# #253 (R-ACC-90): hasta el limite por minuto las peticiones se admiten sin excepcion
def test_bajo_el_limite_por_minuto_no_lanza(fake_redis):
    limiter = _limiter(fake_redis, per_minute=3)
    uid = _user_id()

    for _ in range(3):
        limiter.check(uid)


# #253 (R-ACC-90): la peticion limite+1 lanza RateLimitExceededException con retry_after de la ventana de minuto
def test_superar_el_limite_por_minuto_lanza_con_retry_after(fake_redis):
    limiter = _limiter(fake_redis, per_minute=3)
    uid = _user_id()
    for _ in range(3):
        limiter.check(uid)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == MINUTE_WINDOW


# #253 (R-ACC-90): el limite diario es independiente del de minuto (minuto alto, dia bajo)
def test_limite_diario_bloquea_aunque_el_minuto_no_se_haya_agotado(fake_redis):
    limiter = _limiter(fake_redis, per_minute=100, per_day=2)
    uid = _user_id()
    limiter.check(uid)
    limiter.check(uid)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == DAY_WINDOW


# #253 (R-ACC-90): al expirar la ventana de minuto el usuario vuelve a ser admitido
def test_ventana_de_minuto_expirada_vuelve_a_admitir(fake_redis):
    limiter = _limiter(fake_redis, per_minute=1, per_day=100)
    uid = _user_id()
    limiter.check(uid)
    with pytest.raises(RateLimitExceededException):
        limiter.check(uid)

    _expirar(fake_redis, f"assistant:rate:minute:{uid}")

    limiter.check(uid)


# #253 (R-ACC-90): el contador es por usuario; agotar el de un usuario no afecta a otro
def test_usuarios_distintos_no_comparten_contador(fake_redis):
    limiter = _limiter(fake_redis, per_minute=1, per_day=100)
    usuario_a = _user_id()
    usuario_b = _user_id()
    limiter.check(usuario_a)
    with pytest.raises(RateLimitExceededException):
        limiter.check(usuario_a)

    limiter.check(usuario_b)


# #253 (R-ACC-91): Redis caido lanza ServiceUnavailableException (el endpoint responde 503)
def test_redis_caido_lanza_service_unavailable():
    limiter = _limiter(FakeRedisClient(raise_errors=True))

    with pytest.raises(ServiceUnavailableException):
        limiter.check(_user_id())


# #253 (R-ACC-90): sin variables de entorno, build usa 10 peticiones por minuto
def test_build_sin_variables_usa_limite_por_minuto_de_10(fake_redis, monkeypatch):
    monkeypatch.delenv(ENV_MINUTE, raising=False)
    monkeypatch.delenv(ENV_DAY, raising=False)
    limiter = build_assistant_rate_limiter()
    uid = _user_id()
    for _ in range(10):
        limiter.check(uid)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == MINUTE_WINDOW


# #253 (R-ACC-90): sin variables de entorno, build usa 100 peticiones por dia
def test_build_sin_variables_usa_limite_diario_de_100(fake_redis, monkeypatch):
    monkeypatch.delenv(ENV_MINUTE, raising=False)
    monkeypatch.delenv(ENV_DAY, raising=False)
    limiter = build_assistant_rate_limiter()
    uid = _user_id()
    for _ in range(100):
        limiter.check(uid)
        # Se libera la ventana de minuto para aislar el limite diario.
        _expirar(fake_redis, f"assistant:rate:minute:{uid}")

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == DAY_WINDOW


# #253 (R-ACC-90): los valores validos de entorno sustituyen a los defectos
@pytest.mark.parametrize(
    ("per_minute", "per_day", "retry_after_esperado"),
    [
        ("2", "100", MINUTE_WINDOW),
        ("50", "2", DAY_WINDOW),
    ],
)
def test_build_aplica_variables_de_entorno_validas(fake_redis, monkeypatch, per_minute, per_day, retry_after_esperado):
    monkeypatch.setenv(ENV_MINUTE, per_minute)
    monkeypatch.setenv(ENV_DAY, per_day)
    limiter = build_assistant_rate_limiter()
    uid = _user_id()
    limiter.check(uid)
    limiter.check(uid)

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == retry_after_esperado


# #253 (R-ACC-90): un valor de minuto invalido o menor que 1 cae al defecto de 10
@pytest.mark.parametrize("valor", ["0", "-3", "abc", ""])
def test_build_minuto_invalido_cae_al_defecto(fake_redis, monkeypatch, valor):
    monkeypatch.setenv(ENV_MINUTE, valor)
    monkeypatch.delenv(ENV_DAY, raising=False)
    limiter = build_assistant_rate_limiter()
    uid = _user_id()
    for _ in range(10):
        limiter.check(uid)

    with pytest.raises(RateLimitExceededException):
        limiter.check(uid)


# #253 (R-ACC-90): un valor diario invalido o menor que 1 cae al defecto de 100
@pytest.mark.parametrize("valor", ["0", "-3", "abc", ""])
def test_build_diario_invalido_cae_al_defecto(fake_redis, monkeypatch, valor):
    monkeypatch.delenv(ENV_MINUTE, raising=False)
    monkeypatch.setenv(ENV_DAY, valor)
    limiter = build_assistant_rate_limiter()
    uid = _user_id()
    for _ in range(100):
        limiter.check(uid)
        _expirar(fake_redis, f"assistant:rate:minute:{uid}")

    with pytest.raises(RateLimitExceededException) as exc_info:
        limiter.check(uid)

    assert exc_info.value.retry_after == DAY_WINDOW
