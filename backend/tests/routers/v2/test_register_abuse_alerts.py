"""Avisos agrupados al PA por abuso en /v2/auth/register, /resend-verification y /verify-email (issue #470).

Reglas: docs/producto/notificaciones-administrador.md (#470, I-04): umbral N por tipo dentro de 15 min, un aviso por
PA con company_id NULL y url /admin/audit-logs, cooldown de 60 min y fail-open si Redis cae. Umbrales: R-ACC-92
(dominio desechable, 422), R-ACC-90 (limite 429) y R-ACC-85 (verificacion fallida, 400). Respuestas HTTP sin cambios:
R-ACC-90, R-ACC-92.

El correo de verificacion y el despacho push se sustituyen por dobles: no hay SMTP ni push reales.
Los avisos se leen de models.NotificationEvent filtrando por kind y por el PA creado en el test (xdist comparte BD).
"""

import secrets

import email_utils
import models
import pytest
import redis_config
from src.access.infrastructure.redis_rate_limiter import RATE_LIMIT_MESSAGE
from src.push.domain.admin_notification_policy import ADMIN_PAYLOADS
from src.push.domain.entities.notification_event import (
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
)
from src.push.infrastructure import background_tasks_queue

from tests.factories import make_user
from tests.fakes import FakeRedisClient

REGISTER_URL = "/v2/auth/register"
RESEND_URL = "/v2/auth/resend-verification"
VERIFY_URL = "/v2/auth/verify-email"
AUDIT_URL = "/admin/audit-logs"

def _disposable_422(email: str) -> dict:
    """R-ACC-92: cuerpo exacto del 422 por dominio desechable; `input` es el correo enviado tal cual."""
    return {
        "detail": [
            {
                "type": "value_error",
                "loc": ["body", "email"],
                "msg": "Value error, No se admite este correo. Usa otra direccion de correo.",
                "input": email,
                "ctx": {"error": {}},
            }
        ]
    }


@pytest.fixture(autouse=True)
def sin_despacho(monkeypatch):
    """El despacho real no forma parte de estas pruebas: el aviso queda pendiente en BD."""

    async def _no_dispatch(event_ids: list[str]) -> None:
        return None

    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _no_dispatch)


@pytest.fixture(autouse=True)
def correo_simulado(monkeypatch):
    """Sustituye el envio de verificacion: no se usa SMTP real."""

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        return None

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)


@pytest.fixture
def pa(db):
    """PA activo: destinatario de los avisos de esta prueba."""
    return make_user(db, role="admin")


def _hex() -> str:
    return secrets.token_hex(4)


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _register(client, email: str):
    return client.post(
        REGISTER_URL,
        json={"email": email, "password": _pw(), "first_name": "Ana", "last_name": "Lopez"},
    )


def _resend(client, email: str):
    return client.post(RESEND_URL, json={"email": email})


def _verify(client, token: str):
    return client.post(VERIFY_URL, json={"token": token})


def _alerts(db, pa, kind: str) -> list[models.NotificationEvent]:
    """Avisos del tipo dirigidos a este PA (la BD puede tener avisos de otros tests en paralelo)."""
    return (
        db.query(models.NotificationEvent)
        .filter(models.NotificationEvent.kind == kind, models.NotificationEvent.target_user_id == pa.id)
        .all()
    )


def _body(kind: str, n: int) -> str:
    return ADMIN_PAYLOADS[kind]["body"].replace("{n}", str(n))


def _assert_alert(event: models.NotificationEvent, kind: str, n: int) -> None:
    """#470 (I-04): aviso sin empresa, pendiente, con el cuerpo del umbral alcanzado y la url de auditoria."""
    assert event.company_id is None
    assert event.status == "pendiente"
    assert event.title == ADMIN_PAYLOADS[kind]["title"]
    assert event.body == _body(kind, n)
    assert "{n}" not in event.body
    assert event.url == AUDIT_URL


def _cooldown_key(kind: str) -> str:
    return f"abuse:alert:{kind}:cooldown"


def _assert_rate_limited(resp) -> None:
    """R-ACC-90: 429 con Retry-After entero entre 1 y 3600 s y el mensaje generico de siempre."""
    assert resp.status_code == 429, resp.text
    retry_after = resp.headers.get("Retry-After")
    assert retry_after is not None, "falta la cabecera Retry-After"
    assert retry_after.isdigit() and 0 < int(retry_after) <= 3600, retry_after
    assert resp.json() == {"detail": RATE_LIMIT_MESSAGE}


# --- 1. Umbral por tipo: N-1 no avisa, N avisa una vez por PA -------------------------------------------------


def test_disposable_alert_fires_on_fifth_block_across_register_and_resend(client, db, pa, fake_redis):
    """#470 (I-04), R-ACC-92: 4 rechazos por dominio desechable (register y resend) no avisan; el 5o crea 1 aviso."""
    emails = [f"abuse_{_hex()}@mailinator.com" for _ in range(5)]
    for email in emails[:3]:
        assert _register(client, email).status_code == 422
    assert _resend(client, emails[3]).status_code == 422
    assert _alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED) == []

    assert _resend(client, emails[4]).status_code == 422

    events = _alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED)
    assert len(events) == 1
    _assert_alert(events[0], KIND_PA_REGISTER_DISPOSABLE_BLOCKED, 5)


def test_rate_limited_alert_fires_on_third_429(client, db, pa, fake_redis):
    """#470 (I-04), R-ACC-90: tras 3 altas, los 429 2o y 1o no avisan; el 3er 429 crea 1 aviso con n=3."""
    email = f"rate_{_hex()}@vesotel.com"
    for _ in range(3):
        assert _register(client, email).status_code == 202

    _assert_rate_limited(_register(client, email))
    _assert_rate_limited(_register(client, email))
    assert _alerts(db, pa, KIND_PA_REGISTER_RATE_LIMITED) == []

    _assert_rate_limited(_register(client, email))

    events = _alerts(db, pa, KIND_PA_REGISTER_RATE_LIMITED)
    assert len(events) == 1
    _assert_alert(events[0], KIND_PA_REGISTER_RATE_LIMITED, 3)


def test_rate_limited_alert_counts_429_from_register_and_resend_together(client, db, pa, fake_redis):
    """#470 (I-04), R-ACC-90: el contador de 429 es por tipo, no por endpoint: register y resend suman."""
    email = f"mixed_{_hex()}@vesotel.com"
    for _ in range(3):
        assert _register(client, email).status_code == 202
    _assert_rate_limited(_register(client, email))
    _assert_rate_limited(_register(client, email))
    assert _alerts(db, pa, KIND_PA_REGISTER_RATE_LIMITED) == []

    for _ in range(3):
        assert _resend(client, email).status_code == 202
    _assert_rate_limited(_resend(client, email))

    events = _alerts(db, pa, KIND_PA_REGISTER_RATE_LIMITED)
    assert len(events) == 1
    _assert_alert(events[0], KIND_PA_REGISTER_RATE_LIMITED, 3)


def test_verify_email_abuse_alert_fires_on_fifteenth_invalid_token(client, db, pa, fake_redis):
    """#470 (I-04), R-ACC-85: 14 tokens invalidos (400) no avisan; el 15o crea 1 aviso con n=15."""
    for _ in range(14):
        resp = _verify(client, secrets.token_urlsafe(32))
        assert resp.status_code == 400, resp.text
    assert _alerts(db, pa, KIND_PA_VERIFY_EMAIL_ABUSE) == []

    resp = _verify(client, secrets.token_urlsafe(32))

    assert resp.status_code == 400, resp.text
    events = _alerts(db, pa, KIND_PA_VERIFY_EMAIL_ABUSE)
    assert len(events) == 1
    _assert_alert(events[0], KIND_PA_VERIFY_EMAIL_ABUSE, 15)


def test_each_active_pa_receives_its_own_alert(client, db, fake_redis):
    """#470 (I-04): el aviso se crea uno por cada PA activo, con company_id NULL."""
    pa_one = make_user(db, role="admin")
    pa_two = make_user(db, role="admin")
    for _ in range(5):
        assert _register(client, f"abuse_{_hex()}@mailinator.com").status_code == 422

    events = _alerts(db, pa_one, KIND_PA_REGISTER_DISPOSABLE_BLOCKED) + _alerts(
        db, pa_two, KIND_PA_REGISTER_DISPOSABLE_BLOCKED
    )
    assert sorted(event.target_user_id for event in events) == sorted([pa_one.id, pa_two.id])
    for event in events:
        _assert_alert(event, KIND_PA_REGISTER_DISPOSABLE_BLOCKED, 5)


# --- 2. Cooldown: no repetir dentro de la hora, volver a avisar al expirar -----------------------------------


def test_disposable_alert_respects_cooldown_then_fires_again_after_expiry(client, db, pa, fake_redis):
    """#470 (I-04): tras el aviso, mas rechazos no crean otro mientras dure el cooldown; al caducar, vuelve a avisar."""
    for _ in range(5):
        assert _register(client, f"cool_{_hex()}@mailinator.com").status_code == 422
    assert len(_alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED)) == 1
    assert _cooldown_key(KIND_PA_REGISTER_DISPOSABLE_BLOCKED) in fake_redis.store

    for _ in range(3):
        assert _register(client, f"cool_{_hex()}@mailinator.com").status_code == 422
    assert len(_alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED)) == 1

    # Simula la caducidad del cooldown (60 min) con el contador todavia sobre el umbral.
    fake_redis.delete(_cooldown_key(KIND_PA_REGISTER_DISPOSABLE_BLOCKED))
    assert _register(client, f"cool_{_hex()}@mailinator.com").status_code == 422

    events = _alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED)
    assert len(events) == 2
    assert sorted(event.body for event in events) == sorted(
        [_body(KIND_PA_REGISTER_DISPOSABLE_BLOCKED, 5), _body(KIND_PA_REGISTER_DISPOSABLE_BLOCKED, 9)]
    )


def test_verify_email_alert_respects_cooldown(client, db, pa, fake_redis):
    """#470 (I-04): el cooldown tambien aplica a verificacion fallida: 15 invalidos avisan una vez en la hora."""
    for _ in range(15):
        assert _verify(client, secrets.token_urlsafe(32)).status_code == 400
    for _ in range(5):
        assert _verify(client, secrets.token_urlsafe(32)).status_code == 400

    assert len(_alerts(db, pa, KIND_PA_VERIFY_EMAIL_ABUSE)) == 1


# --- 3. Fail-open: Redis caido no cambia la respuesta ni crea avisos ----------------------------------------


def test_disposable_block_still_422_and_no_alert_when_redis_is_down(client, db, pa):
    """#470 (fail-open), R-ACC-92: con Redis caido el 422 de dominio desechable sigue igual y no hay aviso."""
    redis_config.redis_manager._client = FakeRedisClient(raise_errors=True)

    for _ in range(5):
        email = f"down_{_hex()}@mailinator.com"
        resp = _register(client, email)
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"][0]["input"] == email

    assert _alerts(db, pa, KIND_PA_REGISTER_DISPOSABLE_BLOCKED) == []


def test_verify_email_invalid_token_still_400_and_no_alert_when_redis_is_down(client, db, pa):
    """#470 (fail-open), R-ACC-85: con Redis caido verify-email sigue dando 400 y no crea aviso, tambien en el umbral."""
    redis_config.redis_manager._client = FakeRedisClient(raise_errors=True)

    for _ in range(15):
        resp = _verify(client, secrets.token_urlsafe(32))
        assert resp.status_code == 400, resp.text
        assert resp.json() == {"detail": "Enlace de verificacion invalido o caducado"}

    assert _alerts(db, pa, KIND_PA_VERIFY_EMAIL_ABUSE) == []


# --- 4. Respuestas HTTP sin cambios ------------------------------------------------------------------------


def test_register_disposable_422_body_is_unchanged_with_uppercase_input(client, db, pa, fake_redis):
    """R-ACC-92: el 422 de register es exactamente el de siempre, con el correo enviado tal cual en `input`."""
    email = f"Probe.{_hex()}@MAILINATOR.com"

    resp = _register(client, email)

    assert resp.status_code == 422
    assert resp.json() == _disposable_422(email)


def test_resend_disposable_422_body_is_unchanged_with_uppercase_input(client, db, pa, fake_redis):
    """R-ACC-92: el 422 de resend-verification es exactamente el de siempre, con el correo enviado tal cual."""
    email = f"Probe.{_hex()}@MAILINATOR.com"

    resp = _resend(client, email)

    assert resp.status_code == 422
    assert resp.json() == _disposable_422(email)


def test_disposable_rejection_creates_no_rate_limit_or_user_state(client, db, pa, fake_redis):
    """R-ACC-92, R-ACC-90: un rechazo por dominio desechable no toca los contadores abuse:register/abuse:resend."""
    email = f"clean_{_hex()}@mailinator.com"

    assert _register(client, email).status_code == 422
    assert _resend(client, email).status_code == 422

    assert not any(key.startswith(("abuse:register:", "abuse:resend:")) for key in fake_redis.store)
    assert db.query(models.User).filter(models.User.email == email.lower()).count() == 0


def test_rate_limit_429_is_unchanged_with_retry_after(client, db, pa, fake_redis):
    """R-ACC-90: el cuarto alta con el mismo correo da 429 con Retry-After y el mismo cuerpo de siempre."""
    email = f"same_{_hex()}@vesotel.com"
    for _ in range(3):
        assert _register(client, email).status_code == 202

    _assert_rate_limited(_register(client, email))
