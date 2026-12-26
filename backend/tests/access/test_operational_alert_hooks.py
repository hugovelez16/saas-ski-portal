"""Enganches de acceso para los avisos operativos del PA (issue #471).

Cubre: el fallo del correo de verificacion o reenvio notifica por `verification_failure_alert`, y el limitador de
tasa llama a `on_down` cuando el conteo falla (R-ACC-84, R-ACC-91).
"""

import logging
import secrets
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from src.access.application.use_cases.auth.models import VerificationEmailTask
from src.access.application.use_cases.auth.register_user import RegisterUserUseCase
from src.access.application.use_cases.auth.resend_verification import ResendVerificationUseCase
from src.access.infrastructure.redis_rate_limiter import RedisRateLimiter
from src.shared.domain.domain_exceptions import RateLimitExceededException, ServiceUnavailableException

from tests.fakes import FakeRedisClient

WINDOW = 60

_BASE_DEPS = ("user_repo", "verification_repo", "mailer", "rate_limiter")
_REGISTER_DEPS = (*_BASE_DEPS, "company_repo", "member_repo", "hasher", "audit_log")


def _use_case(cls, deps, mailer, **extra):
    kwargs = {name: MagicMock() for name in deps}
    kwargs["mailer"] = mailer
    return cls(**kwargs, **extra)


CASES = [(RegisterUserUseCase, _REGISTER_DEPS), (ResendVerificationUseCase, _BASE_DEPS)]


def _task() -> VerificationEmailTask:
    return VerificationEmailTask(
        user_id="u-1",
        email=f"{secrets.token_hex(4)}@test.com",
        first_name="Test",
        token=secrets.token_urlsafe(),
    )


def _mailer(*, fails: bool):
    error = RuntimeError("smtp caido") if fails else None
    return SimpleNamespace(send_verification=AsyncMock(side_effect=error))


def _alert(*, fails: bool = False):
    error = RuntimeError("aviso caido") if fails else None
    return SimpleNamespace(notify=AsyncMock(side_effect=error))


@pytest.mark.parametrize(("cls", "deps"), CASES)
async def test_fallo_del_correo_notifica(cls, deps):
    """#471 / R-ACC-84: si el mailer falla se llama a notify() una vez."""
    alert = _alert()

    await _use_case(cls, deps, _mailer(fails=True), verification_failure_alert=alert).send_verification_email(_task())

    alert.notify.assert_awaited_once_with()


@pytest.mark.parametrize(("cls", "deps"), CASES)
async def test_envio_correcto_no_notifica(cls, deps):
    """#471: sin fallo no hay aviso."""
    alert = _alert()

    await _use_case(cls, deps, _mailer(fails=False), verification_failure_alert=alert).send_verification_email(_task())

    alert.notify.assert_not_awaited()


@pytest.mark.parametrize(("cls", "deps"), CASES)
async def test_un_fallo_de_notify_no_se_propaga(cls, deps):
    """#471: el aviso es accesorio; su excepcion se absorbe."""
    alert = _alert(fails=True)

    await _use_case(cls, deps, _mailer(fails=True), verification_failure_alert=alert).send_verification_email(_task())

    alert.notify.assert_awaited_once_with()


@pytest.mark.parametrize(("cls", "deps"), CASES)
async def test_sin_puerto_de_aviso_el_fallo_sigue_absorbido(cls, deps):
    """R-ACC-84: el kwarg es opcional."""
    await _use_case(cls, deps, _mailer(fails=True)).send_verification_email(_task())


@pytest.mark.parametrize(("cls", "deps"), CASES)
async def test_el_correo_no_aparece_en_logs_si_el_aviso_tambien_falla(cls, deps, caplog):
    """#471: el error SMTP con el correo no se encadena en el log del aviso fallido (trazas incluidas)."""
    task = _task()
    mailer = SimpleNamespace(send_verification=AsyncMock(side_effect=Exception(f"smtp rechazo {task.email}")))

    with caplog.at_level(logging.DEBUG):
        await _use_case(cls, deps, mailer, verification_failure_alert=_alert(fails=True)).send_verification_email(task)

    assert "No se pudo avisar al PA" in caplog.text
    assert task.email not in caplog.text


# --- Limitador de tasa ---


def _limiter(client, on_down) -> RedisRateLimiter:
    return RedisRateLimiter(manager=SimpleNamespace(client=client), on_down=on_down)


def _hit(limiter, limit: int = 3) -> None:
    limiter.hit("abuse:test:on-down", limit=limit, window_seconds=WINDOW)


@pytest.mark.parametrize("client", [FakeRedisClient(raise_errors=True), None])
def test_on_down_se_llama_cuando_el_conteo_falla(client):
    """#471 / R-ACC-91: on_down se llama y sigue saliendo el 503."""
    on_down = MagicMock()

    with pytest.raises(ServiceUnavailableException):
        _hit(_limiter(client, on_down))

    on_down.assert_called_once_with()


def test_on_down_no_se_llama_en_backoff():
    """#471 / R-ACC-91: en backoff no hay conteo ni aviso."""
    on_down = MagicMock()
    manager = SimpleNamespace(client=FakeRedisClient(), _in_backoff=lambda: True)

    with pytest.raises(ServiceUnavailableException):
        _hit(RedisRateLimiter(manager=manager, on_down=on_down))

    on_down.assert_not_called()


def test_on_down_no_se_llama_si_va_bien_ni_al_superar_el_limite():
    """#471 / R-ACC-90: un 429 no es una caida de Redis."""
    on_down = MagicMock()
    limiter = _limiter(FakeRedisClient(), on_down)

    _hit(limiter, limit=1)
    with pytest.raises(RateLimitExceededException):
        _hit(limiter, limit=1)

    on_down.assert_not_called()


def test_si_on_down_lanza_sigue_saliendo_el_503():
    """#471: un fallo del aviso no cambia la respuesta."""
    on_down = MagicMock(side_effect=RuntimeError("aviso caido"))

    with pytest.raises(ServiceUnavailableException):
        _hit(_limiter(FakeRedisClient(raise_errors=True), on_down))

    on_down.assert_called_once_with()
