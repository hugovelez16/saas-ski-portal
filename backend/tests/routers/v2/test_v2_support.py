"""Pruebas HTTP de `POST /v2/support/reports` (issue #59).

Reglas: autenticacion obligatoria, bloqueo en suplantacion, validacion del cuerpo (maximos, claves
permitidas, tamano del technical_detail, reportes manuales exigen subject y description), limite de
5 reportes por usuario y hora (429), user_id y company_id tomados del token y nunca del cuerpo.

El notificador se sustituye siempre por un doble que registra las llamadas: el correo real nunca se envia.
"""

import json
import uuid

import models
import pytest
from routers.v2 import deps as v2_deps

from tests.factories import as_user, make_company, make_member, make_user

ENDPOINT = "/v2/support/reports"
MAX_TECHNICAL_DETAIL_BYTES = 4096


class RecordingNotifier:
    """Doble del notificador: registra (report, reporter_email) y no envia correo."""

    def __init__(self, error: Exception | None = None):
        self.calls: list = []
        self.error = error

    async def notify(self, report, reporter_email: str) -> None:
        self.calls.append((report, reporter_email))
        if self.error is not None:
            raise self.error


@pytest.fixture
def notifier(client):
    """Sustituye el notificador por un doble durante el test (el SMTP real no se usa)."""
    double = RecordingNotifier()
    client.app.dependency_overrides[v2_deps.get_support_notifier] = lambda: double
    yield double
    client.app.dependency_overrides.pop(v2_deps.get_support_notifier, None)


@pytest.fixture
def world(db):
    company = make_company(db, name="Escuela Soporte")
    other_company = make_company(db, name="Otra Escuela Soporte")
    worker = make_user(db)
    other_worker = make_user(db)
    make_member(db, worker, company, role="worker")
    make_member(db, other_worker, company, role="worker")
    pa = make_user(db, role="admin")
    return type(
        "World",
        (),
        {"company": company, "other_company": other_company, "worker": worker, "other_worker": other_worker, "pa": pa},
    )()


def _manual(**overrides):
    body = {
        "type": "manual",
        "subject": "No carga la jornada",
        "description": "Al abrir el parte aparece una pantalla en blanco.",
        "url": "/jornadas",
    }
    body.update(overrides)
    return body


def _error(**overrides):
    body = {
        "type": "error",
        "technical_detail": {
            "endpoint": "/v2/jornadas",
            "method": "GET",
            "status": 500,
            "message": "Internal Server Error",
            "request_id": "req-abc12345",
        },
    }
    body.update(overrides)
    return body


def test_reporte_manual_valido_devuelve_201_y_usa_ids_del_token(client, db, world, notifier):
    """Issue #59, R-ACC-33: 201 con id; user_id y company_id salen del token, no del cuerpo."""
    as_user(client, world.worker, world.company)
    body = _manual(user_id=str(world.other_worker.id), company_id=str(world.other_company.id))

    resp = client.post(ENDPOINT, json=body, headers={"User-Agent": "agente-prueba/1.0"})

    assert resp.status_code == 201, resp.text
    report_id = resp.json()["id"]
    uuid.UUID(report_id)
    row = db.query(models.SupportReport).filter_by(id=uuid.UUID(report_id)).one()
    assert str(row.user_id) == str(world.worker.id)
    assert str(row.company_id) == str(world.company.id)
    assert row.type == "manual"
    assert row.status == "nuevo"
    assert row.subject == "No carga la jornada"
    assert row.user_agent == "agente-prueba/1.0"


def test_sin_token_devuelve_401(client, db, world):
    """Issue #59, R-ACC-15: sin token el endpoint responde 401."""
    client.cookies.clear()

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 401, resp.text
    assert db.query(models.SupportReport).count() == 0


def test_usuario_inactivo_devuelve_401_sin_guardar(client, db, world, notifier):
    """Issue #59, R-ACC-16: usuario inactivo => 401 y no se guarda nada."""
    inactive = make_user(db, is_active=False)
    as_user(client, inactive, world.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 401, resp.text
    assert db.query(models.SupportReport).count() == 0
    assert notifier.calls == []


def test_suplantacion_devuelve_403_sin_guardar(client, db, world, notifier):
    """Issue #59, R-ACC-66: en suplantacion (solo lectura) el reporte esta prohibido."""
    as_user(client, world.worker, world.company, scope="impersonated", claims={"admin_user_id": str(world.pa.id)})

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 403, resp.text
    assert db.query(models.SupportReport).count() == 0
    assert notifier.calls == []


@pytest.mark.parametrize("missing", ["subject", "description"])
def test_manual_sin_subject_o_description_devuelve_422(client, db, world, notifier, missing):
    """Issue #59: un reporte manual exige subject y description."""
    as_user(client, world.worker, world.company)
    body = _manual()
    del body[missing]

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text
    assert db.query(models.SupportReport).count() == 0


@pytest.mark.parametrize(
    "body",
    [
        _manual(subject="a" * 201),
        _manual(description="a" * 5001),
        _manual(url="x" * 2001),
    ],
    ids=["subject-201", "description-5001", "url-2001"],
)
def test_maximos_de_longitud_devuelven_422(client, db, world, notifier, body):
    """Issue #59: subject 200, description 5000 y url 2000 como maximos."""
    as_user(client, world.worker, world.company)

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text
    assert db.query(models.SupportReport).count() == 0


def test_maximos_exactos_se_aceptan(client, db, world, notifier):
    """Issue #59: en el maximo exacto (200/5000/2000) el reporte se acepta."""
    as_user(client, world.worker, world.company)
    body = _manual(subject="a" * 200, description="d" * 5000, url="u" * 2000)

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 201, resp.text


def test_clave_no_permitida_en_technical_detail_devuelve_422(client, db, world, notifier):
    """Issue #59: technical_detail solo admite endpoint, method, status, message y request_id."""
    as_user(client, world.worker, world.company)
    body = _error()
    body["technical_detail"]["cookie"] = "valor-no-permitido"

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text
    assert db.query(models.SupportReport).count() == 0


def test_technical_detail_mayor_de_4kb_devuelve_422(client, db, world, notifier):
    """Issue #59: el technical_detail serializado no puede superar 4096 bytes.

    Con los maximos por campo (message 1000, endpoint 500) la version ASCII no llega a 4 KB, por lo que
    el caso se construye con caracteres no ASCII: json.dumps los escapa y el tamano serializado crece.
    """
    as_user(client, world.worker, world.company)
    detail = {"endpoint": "ñ" * 500, "message": "ñ" * 1000}
    assert len(json.dumps(detail).encode()) > MAX_TECHNICAL_DETAIL_BYTES
    body = _error(technical_detail=detail)

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text
    assert db.query(models.SupportReport).count() == 0


def test_message_de_technical_detail_por_encima_del_maximo_devuelve_422(client, db, world, notifier):
    """Issue #59: message admite como maximo 1000 caracteres."""
    as_user(client, world.worker, world.company)
    body = _error(technical_detail={"message": "m" * 1001})

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text


def test_reporte_de_error_con_technical_detail_sin_subject_ni_description_devuelve_201(client, db, world, notifier):
    """Issue #59: un reporte de tipo error no exige subject ni description."""
    as_user(client, world.worker, world.company)

    resp = client.post(ENDPOINT, json=_error())

    assert resp.status_code == 201, resp.text
    row = db.query(models.SupportReport).filter_by(id=uuid.UUID(resp.json()["id"])).one()
    assert row.type == "error"
    assert row.subject is None
    assert row.description is None
    assert row.technical_detail == {
        "endpoint": "/v2/jornadas",
        "method": "GET",
        "status": 500,
        "message": "Internal Server Error",
        "request_id": "req-abc12345",
    }


def test_technical_detail_en_reporte_manual_devuelve_422(client, db, world, notifier):
    """Issue #59: technical_detail solo se admite en reportes de tipo error."""
    as_user(client, world.worker, world.company)
    body = _manual(technical_detail={"endpoint": "/v2/jornadas"})

    resp = client.post(ENDPOINT, json=body)

    assert resp.status_code == 422, resp.text
    assert db.query(models.SupportReport).count() == 0


def test_sexto_reporte_del_mismo_usuario_devuelve_429_y_otro_usuario_sigue_con_201(client, db, world, notifier):
    """Issue #59: 5 reportes por usuario y hora; el 6.o responde 429 y otro usuario no se ve afectado."""
    as_user(client, world.worker, world.company)
    for _ in range(5):
        ok = client.post(ENDPOINT, json=_manual())
        assert ok.status_code == 201, ok.text

    blocked = client.post(ENDPOINT, json=_manual())
    assert blocked.status_code == 429, blocked.text
    assert db.query(models.SupportReport).filter_by(user_id=world.worker.id).count() == 5

    as_user(client, world.other_worker, world.company)
    other = client.post(ENDPOINT, json=_manual())
    assert other.status_code == 201, other.text


def test_fallo_del_notificador_devuelve_201_y_guarda_la_fila(client, db, world):
    """Issue #59: si el correo falla, el reporte sigue guardado y la respuesta es 201."""
    failing = RecordingNotifier(error=RuntimeError("SMTP caido"))
    client.app.dependency_overrides[v2_deps.get_support_notifier] = lambda: failing
    try:
        as_user(client, world.worker, world.company)

        resp = client.post(ENDPOINT, json=_manual())
    finally:
        client.app.dependency_overrides.pop(v2_deps.get_support_notifier, None)

    assert resp.status_code == 201, resp.text
    assert len(failing.calls) == 1
    assert db.query(models.SupportReport).filter_by(id=uuid.UUID(resp.json()["id"])).count() == 1


def test_usuario_sin_cid_guarda_company_id_nulo(client, db, world, notifier):
    """Issue #59: sin empresa activa en el token, company_id queda NULL."""
    as_user(client, world.worker)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    row = db.query(models.SupportReport).filter_by(id=uuid.UUID(resp.json()["id"])).one()
    assert row.company_id is None
    assert str(row.user_id) == str(world.worker.id)


def test_notificacion_se_envia_al_doble_y_nunca_al_smtp_real(client, db, world, notifier):
    """Issue #59: el reporte notifica una vez, con el correo del reportante, mediante el doble."""
    as_user(client, world.worker, world.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    assert len(notifier.calls) == 1
    report, reporter_email = notifier.calls[0]
    assert reporter_email == world.worker.email
    assert str(report.id) == resp.json()["id"]
