"""Preferencias push por usuario y empresa (issue #99) en la API v2.

Rutas: GET y PUT /v2/companies/{company_id}/push-preferences/me.

Reglas: #99 (contrato API: GET sin fila devuelve defaults sin crearla; PUT guarda; consent_at al activar y
consent_revoked_at al desactivar conservando consent_at; quiet_hours mal formada o con zona invalida -> 422;
cuerpo con user_id -> 422 porque el usuario sale del token), R-ACC-66 (en suplantacion el PUT responde 403),
ADR-0004 (aislamiento multiempresa: usuario sin membresia o de otra empresa -> 403).
"""

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

WORKER_CLAIMS = {"role": "worker"}
DEFAULTS = {
    "push_enabled": False,
    "push_work_logs": True,
    "push_broadcasts": True,
    "quiet_hours": None,
    "consent_at": None,
    "consent_revoked_at": None,
}
QUIET_HOURS = {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid"}


def _base(company_id) -> str:
    return f"/v2/companies/{company_id}/push-preferences/me"


def _payload(**overrides) -> dict:
    payload = {
        "push_enabled": True,
        "push_work_logs": True,
        "push_broadcasts": False,
        "quiet_hours": QUIET_HOURS,
    }
    payload.update(overrides)
    return payload


def _rows(db, company_id, user_id) -> list:
    db.expire_all()
    return (
        db.query(models.PushPreferences)
        .filter(
            models.PushPreferences.company_id == company_id,
            models.PushPreferences.user_id == user_id,
        )
        .all()
    )


@pytest.fixture
def world(db):
    """Empresa con worker y PA; empresa ajena con su worker; usuario sin membresia en ninguna."""
    company = make_company(db, name="Escuela Norte")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    pa = make_user(db, role="admin")

    other = make_company(db, name="Escuela Sur")
    other_worker = make_user(db)
    make_member(db, other_worker, other, role="worker")

    outsider = make_user(db)

    return {
        "company": company,
        "worker": worker,
        "pa": pa,
        "other": other,
        "other_worker": other_worker,
        "outsider": outsider,
    }


# --- Lectura ---


def test_get_sin_fila_devuelve_los_defaults_y_no_crea_fila(client, db, world):
    """#99 API: sin fila, GET devuelve los defaults (push apagado, avisos de turno y difusiones activos) y no crea fila."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    assert resp.json() == DEFAULTS
    assert _rows(db, company.id, world["worker"].id) == []


# --- Escritura ---


def test_put_guarda_y_el_get_posterior_devuelve_lo_guardado(client, db, world):
    """#99 API: PUT guarda las preferencias del usuario del token y la respuesta coincide con el GET posterior."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    put = client.put(_base(company.id), json=_payload())

    assert put.status_code == 200, put.text
    assert put.json()["push_enabled"] is True
    assert put.json()["push_broadcasts"] is False
    assert put.json()["quiet_hours"] == QUIET_HOURS
    get = client.get(_base(company.id))
    assert get.status_code == 200, get.text
    assert get.json() == put.json()
    assert len(_rows(db, company.id, world["worker"].id)) == 1


def test_put_solo_afecta_a_la_fila_del_usuario_del_token(client, db, world):
    """#99 API: el usuario sale del token; el PUT no crea preferencias para otro usuario de la empresa."""
    company = world["company"]
    make_member(db, world["pa"], company, role="manager")
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    assert client.put(_base(company.id), json=_payload()).status_code == 200

    assert _rows(db, company.id, world["pa"].id) == []


def test_activar_fija_consent_at_y_desactivar_fija_consent_revoked_at_conservando_consent_at(client, db, world):
    """#99 API / consentimiento: activar fija consent_at; desactivar fija consent_revoked_at y conserva consent_at."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    on = client.put(_base(company.id), json=_payload(push_enabled=True))
    assert on.status_code == 200, on.text
    consent_at = on.json()["consent_at"]
    assert consent_at is not None
    assert on.json()["consent_revoked_at"] is None

    off = client.put(_base(company.id), json=_payload(push_enabled=False))

    assert off.status_code == 200, off.text
    assert off.json()["consent_revoked_at"] is not None
    assert off.json()["consent_at"] == consent_at


# --- Autorizacion ---


def test_sin_token_recibe_401(client, db, world):
    """#99 API: sin token, GET y PUT responden 401 y no guardan nada."""
    client.cookies.clear()

    get = client.get(_base(world["company"].id))
    put = client.put(_base(world["company"].id), json=_payload())

    assert get.status_code == 401, get.text
    assert put.status_code == 401, put.text
    assert _rows(db, world["company"].id, world["worker"].id) == []


def test_suplantacion_recibe_403_en_put(client, db, world):
    """R-ACC-66 / #99 API: en suplantacion el PUT responde 403 y no guarda ni crea fila."""
    company = world["company"]
    as_user(
        client, world["worker"], company, scope="impersonated", claims={"admin_user_id": str(world["pa"].id)}
    )

    resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, company.id, world["worker"].id) == []


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_usuario_de_otra_empresa_recibe_403(client, db, world, method):
    """ADR-0004 / #99 API: el worker de la empresa Sur no lee ni escribe preferencias de la empresa Norte (403)."""
    company = world["company"]
    as_user(client, world["other_worker"], world["other"], claims=WORKER_CLAIMS)

    if method == "get":
        resp = client.get(_base(company.id))
    else:
        resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, company.id, world["other_worker"].id) == []


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_usuario_sin_membresia_recibe_403(client, db, world, method):
    """ADR-0004 / #99 API: un usuario sin membresia en la empresa del path recibe 403."""
    company = world["company"]
    as_user(client, world["outsider"], company, claims=WORKER_CLAIMS)

    if method == "get":
        resp = client.get(_base(company.id))
    else:
        resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, company.id, world["outsider"].id) == []


# --- Validacion (422) ---


@pytest.mark.parametrize(
    "quiet_hours",
    [
        {"start": "25:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00"},
        {"start": "08:00", "end": "08:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00", "timezone": "Mars/Olympus"},
        {"start": "23:00:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00", "timezone": "Europe/" + "M" * 80},
    ],
    ids=["hora-25", "falta-timezone", "start-igual-end", "zona-invalida", "start-largo", "timezone-larga"],
)
def test_quiet_hours_mal_formada_responde_422_y_no_guarda(client, db, world, quiet_hours):
    """#99 API: quiet_hours con hora fuera de rango, claves que faltan, start == end o zona invalida -> 422."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    resp = client.put(_base(company.id), json=_payload(quiet_hours=quiet_hours))

    assert resp.status_code == 422, resp.text
    assert _rows(db, company.id, world["worker"].id) == []


def test_user_id_en_el_cuerpo_responde_422(client, db, world):
    """#99 API: el cuerpo no admite user_id (extra=forbid); el destinatario sale del token -> 422."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    resp = client.put(_base(company.id), json=_payload(user_id=str(world["other_worker"].id)))

    assert resp.status_code == 422, resp.text
    assert _rows(db, company.id, world["worker"].id) == []
    assert _rows(db, company.id, world["other_worker"].id) == []
