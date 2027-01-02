"""Pruebas HTTP de `/v2/push/*` (issue #96, Web Push F1).

Rutas: GET vapid-public-key, POST subscriptions, GET subscriptions, DELETE subscriptions/{id}, POST test.
Las suscripciones son de usuario, no de empresa: el usuario sale siempre del token.

El emisor de push se sustituye siempre por un doble que registra las llamadas: ningun test llama a
FCM, Mozilla, Apple ni Windows.
"""

import secrets
from datetime import UTC, datetime

import models
import pytest
from routers.v2 import push_deps

from tests.factories import as_user, make_company, make_user

BASE = "/v2/push"
SUBSCRIPTIONS = f"{BASE}/subscriptions"
TEST_PUSH = f"{BASE}/test"
VAPID_KEY_ENV = "VAPID_PUBLIC_KEY"


def _endpoint(host: str = "fcm.googleapis.com") -> str:
    return f"https://{host}/send/{secrets.token_urlsafe(12)}"


def _body(endpoint: str | None = None, **overrides):
    body = {
        "endpoint": endpoint or _endpoint(),
        "p256dh": secrets.token_urlsafe(65),
        "auth": secrets.token_urlsafe(16),
    }
    body.update(overrides)
    return body


def _insert(db, user, *, endpoint: str | None = None, disabled_at=None):
    """Inserta una fila de suscripcion directamente en la BD de test (no pasa por la API)."""
    row = models.PushSubscription(
        user_id=user.id,
        endpoint=endpoint or _endpoint(),
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        user_agent="agente-prueba/1.0",
        created_at=datetime.now(UTC),
        disabled_at=disabled_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


class RecordingPushSender:
    """Doble del emisor: registra (endpoint, payload) y lanza la excepcion configurada por endpoint."""

    def __init__(self, outcomes: dict | None = None):
        self.calls: list = []
        self.outcomes = outcomes or {}

    async def send(self, subscription, payload: dict) -> None:
        self.calls.append((subscription.endpoint, payload))
        error = self.outcomes.get(subscription.endpoint)
        if error is not None:
            raise error


@pytest.fixture
def sender(client):
    """Sustituye el emisor de push por un doble durante el test (ningun envio real)."""
    double = RecordingPushSender()
    client.app.dependency_overrides[push_deps.get_push_sender] = lambda: double
    yield double
    client.app.dependency_overrides.pop(push_deps.get_push_sender, None)


@pytest.fixture
def world(db):
    return type(
        "World",
        (),
        {
            "worker": make_user(db),
            "other_worker": make_user(db),
            "pa": make_user(db, role="admin"),
            "company": make_company(db),
        },
    )()


# ---------------------------------------------------------------- 401 sin token

def test_vapid_public_key_sin_token_devuelve_401(client, db, world):
    """R-ACC-15, Issue #96, criterio 1: sin token, GET vapid-public-key responde 401."""
    client.cookies.clear()

    resp = client.get(f"{BASE}/vapid-public-key")

    assert resp.status_code == 401, resp.text


def test_alta_sin_token_devuelve_401_y_no_guarda(client, db, world):
    """R-ACC-15, Issue #96, criterio 1: sin token, POST subscriptions responde 401 y no guarda nada."""
    client.cookies.clear()

    resp = client.post(SUBSCRIPTIONS, json=_body())

    assert resp.status_code == 401, resp.text
    assert db.query(models.PushSubscription).count() == 0


def test_listado_sin_token_devuelve_401(client, db, world):
    """R-ACC-15, Issue #96, criterio 1: sin token, GET subscriptions responde 401."""
    client.cookies.clear()

    resp = client.get(SUBSCRIPTIONS)

    assert resp.status_code == 401, resp.text


def test_baja_sin_token_devuelve_401_y_no_borra(client, db, world):
    """R-ACC-15, Issue #96, criterio 1: sin token, DELETE subscriptions/{id} responde 401 y no borra."""
    row = _insert(db, world.worker)
    client.cookies.clear()

    resp = client.delete(f"{SUBSCRIPTIONS}/{row.id}")

    assert resp.status_code == 401, resp.text
    assert db.query(models.PushSubscription).filter_by(id=row.id).count() == 1


def test_test_push_sin_token_devuelve_401_y_no_envia(client, db, world, sender):
    """R-ACC-15, Issue #96, criterio 1: sin token, POST test responde 401 y no envia nada."""
    client.cookies.clear()

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 401, resp.text
    assert sender.calls == []


# ---------------------------------------------------------------- 401 usuario inactivo

def test_alta_con_usuario_inactivo_devuelve_401_y_no_guarda(client, db, world):
    """R-ACC-16, Issue #96: usuario inactivo => POST subscriptions responde 401 y no guarda nada."""
    inactive = make_user(db, is_active=False)
    as_user(client, inactive, world.company)

    resp = client.post(SUBSCRIPTIONS, json=_body())

    assert resp.status_code == 401, resp.text
    assert db.query(models.PushSubscription).count() == 0


def test_listado_con_usuario_inactivo_devuelve_401(client, db, world):
    """R-ACC-16, Issue #96: usuario inactivo => GET subscriptions responde 401 sin devolver nada."""
    inactive = make_user(db, is_active=False)
    _insert(db, inactive)
    as_user(client, inactive, world.company)

    resp = client.get(SUBSCRIPTIONS)

    assert resp.status_code == 401, resp.text
    assert "p256dh" not in resp.text


# ---------------------------------------------------------------- 403 suplantacion


def _impersonate(client, world):
    as_user(client, world.worker, world.company, scope="impersonated", claims={"admin_user_id": str(world.pa.id)})


def test_alta_en_suplantacion_devuelve_403_y_no_guarda(client, db, world):
    """R-ACC-66, Issue #96, criterio 1: en suplantacion (solo lectura) el alta de suscripcion esta prohibida."""
    _impersonate(client, world)

    resp = client.post(SUBSCRIPTIONS, json=_body())

    assert resp.status_code == 403, resp.text
    assert db.query(models.PushSubscription).count() == 0


def test_baja_en_suplantacion_devuelve_403_y_no_borra(client, db, world):
    """R-ACC-66, Issue #96, criterio 1: en suplantacion la baja de suscripcion esta prohibida."""
    row = _insert(db, world.worker)
    _impersonate(client, world)

    resp = client.delete(f"{SUBSCRIPTIONS}/{row.id}")

    assert resp.status_code == 403, resp.text
    assert db.query(models.PushSubscription).filter_by(id=row.id).count() == 1


def test_envio_de_prueba_en_suplantacion_devuelve_403_y_no_envia(client, db, world, sender):
    """R-ACC-66, Issue #96, criterio 1: en suplantacion el envio de prueba (escritura con efectos) esta prohibido."""
    _insert(db, world.worker)
    _impersonate(client, world)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 403, resp.text
    assert sender.calls == []


# ---------------------------------------------------------------- alta 201

def test_alta_devuelve_201_con_id_y_usa_el_user_id_del_token(client, db, world):
    """R-ACC-33 (no aplica: no se usa empresa), Issue #96: 201 con id; el user_id sale del token aunque el cuerpo envie otro."""
    as_user(client, world.worker)
    endpoint = _endpoint()

    resp = client.post(SUBSCRIPTIONS, json=_body(endpoint, user_id=str(world.other_worker.id)))

    assert resp.status_code == 201, resp.text
    assert resp.json()["id"]
    row = db.query(models.PushSubscription).filter_by(endpoint=endpoint).one()
    assert str(row.user_id) == str(world.worker.id)
    assert row.disabled_at is None


def test_alta_repetida_no_duplica_fila_y_reactiva_la_suscripcion(client, db, world):
    """Issue #96, criterio 1: repetir el endpoint no duplica la fila y reactiva una suscripcion deshabilitada."""
    endpoint = _endpoint()
    previa = _insert(db, world.worker, endpoint=endpoint, disabled_at=datetime.now(UTC))
    previa_id = str(previa.id)
    as_user(client, world.worker)

    resp = client.post(SUBSCRIPTIONS, json=_body(endpoint))

    assert resp.status_code == 201, resp.text
    assert db.query(models.PushSubscription).filter_by(endpoint=endpoint).count() == 1
    row = db.query(models.PushSubscription).filter_by(endpoint=endpoint).one()
    assert str(row.id) == previa_id
    assert row.disabled_at is None


# ---------------------------------------------------------------- 422 endpoint invalido

@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/send/abc",
        "https://evil.example.com/send/abc",
        "https://203.0.113.10/send/abc",
        "https://evil.com\\@fcm.googleapis.com/x",
        "https://user:p@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        " https://fcm.googleapis.com/x",
        "https://fcm.googleapis.com/x\n",
    ],
    ids=[
        "sin-https",
        "host-no-permitido",
        "host-ip",
        "barra-invertida-ssrf",
        "userinfo",
        "puerto-no-443",
        "espacio-inicial",
        "salto-de-linea-final",
    ],
)
def test_endpoint_no_valido_devuelve_422_y_no_guarda(client, db, world, endpoint):
    """Issue #96, criterio 1: endpoint sin https, de host no permitido o con IP responde 422."""
    as_user(client, world.worker)

    resp = client.post(SUBSCRIPTIONS, json=_body(endpoint))

    assert resp.status_code == 422, resp.text
    assert db.query(models.PushSubscription).count() == 0


# ---------------------------------------------------------------- listado

def test_listado_devuelve_solo_las_suscripciones_del_usuario_sin_claves(client, db, world):
    """R-ACC-33 (no aplica: no se usa empresa), Issue #96: el listado es del usuario y no expone p256dh ni auth."""
    propia = _insert(db, world.worker)
    _insert(db, world.other_worker)
    as_user(client, world.worker)

    resp = client.get(SUBSCRIPTIONS)

    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [item["id"] for item in items] == [str(propia.id)]
    assert set(items[0].keys()) == {"id", "user_agent", "created_at", "last_success_at", "disabled_at"}
    assert "p256dh" not in items[0]
    assert "auth" not in items[0]


# ---------------------------------------------------------------- baja

def test_baja_propia_devuelve_204_y_borra_la_fila(client, db, world):
    """R-ACC-33 (no aplica: no se usa empresa), Issue #96: DELETE de una suscripcion propia responde 204 y la elimina."""
    row = _insert(db, world.worker)
    as_user(client, world.worker)

    resp = client.delete(f"{SUBSCRIPTIONS}/{row.id}")

    assert resp.status_code == 204, resp.text
    assert db.query(models.PushSubscription).filter_by(id=row.id).count() == 0


def test_baja_de_suscripcion_ajena_devuelve_404_y_no_la_borra(client, db, world):
    """Issue #96, criterio 1: borrar una suscripcion ajena responde 404 y no la elimina."""
    ajena = _insert(db, world.other_worker)
    as_user(client, world.worker)

    resp = client.delete(f"{SUBSCRIPTIONS}/{ajena.id}")

    assert resp.status_code == 404, resp.text
    assert db.query(models.PushSubscription).filter_by(id=ajena.id).count() == 1


def test_baja_de_suscripcion_inexistente_devuelve_404(client, db, world):
    """Issue #96, criterio 1: borrar un id inexistente responde 404.

    El primer DELETE sobre una suscripcion propia debe responder 204; asi el 404 del segundo borrado
    (la fila ya no existe) procede de la ruta real y no de una ruta inexistente.
    """
    row = _insert(db, world.worker)
    as_user(client, world.worker)
    primero = client.delete(f"{SUBSCRIPTIONS}/{row.id}")
    assert primero.status_code == 204, primero.text

    resp = client.delete(f"{SUBSCRIPTIONS}/{row.id}")

    assert resp.status_code == 404, resp.text
    assert resp.json() != {"detail": "Not Found"}


# ---------------------------------------------------------------- clave publica VAPID

def test_vapid_public_key_devuelve_la_clave_del_entorno(client, db, world, monkeypatch):
    """Issue #96, criterio 1: GET vapid-public-key devuelve public_key leida de VAPID_PUBLIC_KEY."""
    clave = secrets.token_urlsafe(65)
    monkeypatch.setenv(VAPID_KEY_ENV, clave)
    as_user(client, world.worker)

    resp = client.get(f"{BASE}/vapid-public-key")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"public_key": clave}


# ---------------------------------------------------------------- envio de prueba

def test_envio_de_prueba_cuenta_enviados_y_fallidos(client, db, world, sender):
    """Issue #96, criterio 1: POST test responde {sent, failed}; solo cuenta suscripciones activas del usuario."""
    from src.push.domain.ports.push_sender_port import PushSendError, PushSubscriptionGoneError

    ok = _insert(db, world.worker)
    gone = _insert(db, world.worker)
    roto = _insert(db, world.worker)
    _insert(db, world.worker, disabled_at=datetime.now(UTC))
    _insert(db, world.other_worker)
    sender.outcomes = {
        gone.endpoint: PushSubscriptionGoneError("410"),
        roto.endpoint: PushSendError("500"),
    }
    as_user(client, world.worker)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sent": 1, "failed": 2}
    enviados = {endpoint for endpoint, _ in sender.calls}
    assert enviados == {ok.endpoint, gone.endpoint, roto.endpoint}


def test_envio_de_prueba_usa_el_payload_de_prueba(client, db, world, sender):
    """Issue #96, criterio 1: el envio de prueba usa el payload fijo de notificacion de prueba."""
    row = _insert(db, world.worker)
    as_user(client, world.worker)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 200, resp.text
    assert sender.calls == [
        (
            row.endpoint,
            {"title": "Notificacion de prueba", "body": "Notificacion de prueba", "url": "/profile"},
        )
    ]


def test_410_en_el_envio_deshabilita_la_suscripcion(client, db, world, sender):
    """Issue #96, criterio 1: un 410 del servicio push deja disabled_at relleno y cuenta como fallido."""
    from src.push.domain.ports.push_sender_port import PushSubscriptionGoneError

    row = _insert(db, world.worker)
    sender.outcomes = {row.endpoint: PushSubscriptionGoneError("410")}
    as_user(client, world.worker)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sent": 0, "failed": 1}
    db.refresh(row)
    assert row.disabled_at is not None


def test_error_que_no_es_410_no_deshabilita_la_suscripcion(client, db, world, sender):
    """Issue #96, criterio 1: un fallo distinto de 404/410 cuenta como fallido sin deshabilitar la suscripcion."""
    from src.push.domain.ports.push_sender_port import PushSendError

    row = _insert(db, world.worker)
    sender.outcomes = {row.endpoint: PushSendError("500")}
    as_user(client, world.worker)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sent": 0, "failed": 1}
    db.refresh(row)
    assert row.disabled_at is None
    assert row.last_success_at is None


def test_exito_en_el_envio_actualiza_last_success_at(client, db, world, sender):
    """Issue #96, criterio 1: un envio correcto rellena last_success_at y no toca disabled_at."""
    row = _insert(db, world.worker)
    as_user(client, world.worker)

    resp = client.post(TEST_PUSH)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sent": 1, "failed": 0}
    db.refresh(row)
    assert row.last_success_at is not None
    assert row.disabled_at is None
