"""Pruebas HTTP del feed iCal por membresia (issue #128).

Rutas (contrato seccion 5):
- /v2/me/calendar-feed: GET, POST (crea o regenera), DELETE (revoca). Autenticadas; empresa = claim `cid`.
- /v2/calendar-feed/{token}.ics: publica, autenticada solo por el token. Token inexistente, revocado,
  regenerado, con usuario, membresia o empresa inactivos responde 404 con el mismo cuerpo.

Las fechas de los turnos se calculan respecto a hoy para caer dentro o fuera de [hoy-3 meses, hoy+12 meses].
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

ME = "/v2/me/calendar-feed"
FEED = "/v2/calendar-feed"
NOT_FOUND_BODY = {"detail": "Not Found"}
HOY = datetime.now(UTC).date()
DENTRO_PASADO = HOY - timedelta(days=60)  # unos 2 meses atras
FUERA_PASADO = HOY - timedelta(days=130)  # mas de 4 meses atras
DENTRO_FUTURO = HOY + timedelta(days=330)  # unos 11 meses adelante
FUERA_FUTURO = HOY + timedelta(days=400)  # mas de 13 meses adelante


@pytest.fixture
def world(db):
    empresa_a = make_company(db, name=f"Escuela A {uuid.uuid4().hex[:6]}")
    empresa_b = make_company(db, name=f"Escuela B {uuid.uuid4().hex[:6]}")
    worker = make_user(db)
    otro = make_user(db)
    pa = make_user(db, role="admin")
    membresia_a = make_member(db, worker, empresa_a)
    make_member(db, worker, empresa_b)
    make_member(db, otro, empresa_a)
    make_member(db, pa, empresa_a, role="manager")
    return SimpleNamespace(
        empresa_a=empresa_a,
        empresa_b=empresa_b,
        worker=worker,
        otro=otro,
        pa=pa,
        membresia_a=membresia_a,
    )


def _crear_token(client, user, company) -> str:
    as_user(client, user, company)
    resp = client.post(ME)
    assert resp.status_code == 201, resp.text
    return resp.json()["token"]


def _feed(client, token: str):
    """GET del feed sin ninguna sesion ni cabecera de autenticacion."""
    client.cookies.clear()
    return client.get(f"{FEED}/{token}.ics")


def _firma(resp):
    """Lo que un cliente externo ve de una respuesta: estado, cuerpo y cabeceras de cache y referrer."""
    return (
        resp.status_code,
        resp.json(),
        resp.headers.get("cache-control"),
        resp.headers.get("referrer-policy"),
    )


def _uid(turno) -> str:
    return f"UID:{turno.id}@saas-ski-portal"


def _sha256(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


# ---------------------------------------------------------------- alta y feed publico


def test_post_crea_el_token_y_devuelve_url_path(client, world):
    """R-ACC-99, R-ACC-97, #128 (criterio 3): POST con sesion crea el token y devuelve url_path del feed."""
    as_user(client, world.worker, world.empresa_a)

    resp = client.post(ME)

    assert resp.status_code == 201, resp.text
    cuerpo = resp.json()
    assert {"token", "url_path", "created_at"} <= set(cuerpo)
    assert len(cuerpo["token"]) >= 32
    assert cuerpo["url_path"] == f"/api/v2/calendar-feed/{cuerpo['token']}.ics"


def test_feed_sin_sesion_devuelve_ics_con_cabeceras_del_contrato(client, world):
    """R-ACC-98, #128 (criterio 3): el feed responde 200 sin cookies ni Authorization, con cabeceras y CRLF."""
    token = _crear_token(client, world.worker, world.empresa_a)

    resp = _feed(client, token)

    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/calendar")
    assert resp.headers["cache-control"] == "private, no-store"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert resp.headers["content-disposition"] == 'inline; filename="turnos.ics"'
    assert resp.text.startswith("BEGIN:VCALENDAR")
    assert resp.text.endswith("\r\n")
    assert resp.text.count("\n") == resp.text.count("\r\n")


def test_feed_incluye_los_turnos_propios_dentro_del_rango(client, db, world):
    """R-ACC-98, R-TUR-28, #128 (criterio 3): aparecen los turnos del usuario en la empresa dentro de [hoy-3m, hoy+12m]."""
    dentro_1 = make_work_log(db, world.worker, world.empresa_a, start_date=DENTRO_PASADO)
    dentro_2 = make_work_log(db, world.worker, world.empresa_a, start_date=DENTRO_FUTURO)
    token = _crear_token(client, world.worker, world.empresa_a)

    resp = _feed(client, token)

    assert _uid(dentro_1) in resp.text
    assert _uid(dentro_2) in resp.text


def test_feed_excluye_fuera_de_rango_otros_usuarios_y_otras_empresas(client, db, world):
    """R-ACC-98, R-TUR-28, #128 (criterio 3): no aparecen turnos fuera del rango, de otro usuario ni de otra empresa."""
    fuera_pasado = make_work_log(db, world.worker, world.empresa_a, start_date=FUERA_PASADO)
    fuera_futuro = make_work_log(db, world.worker, world.empresa_a, start_date=FUERA_FUTURO)
    de_otro_usuario = make_work_log(db, world.otro, world.empresa_a, start_date=DENTRO_PASADO)
    de_otra_empresa = make_work_log(db, world.worker, world.empresa_b, start_date=DENTRO_PASADO)
    token = _crear_token(client, world.worker, world.empresa_a)

    resp = _feed(client, token)

    assert resp.status_code == 200
    for turno in (fuera_pasado, fuera_futuro, de_otro_usuario, de_otra_empresa):
        assert _uid(turno) not in resp.text


def test_token_de_una_empresa_no_devuelve_turnos_de_la_otra(client, db, world):
    """R-ACC-97, R-ACC-98, #128 (criterio 3): el token de A solo da turnos de A; el de B solo da turnos de B."""
    turno_a = make_work_log(db, world.worker, world.empresa_a, start_date=DENTRO_PASADO)
    turno_b = make_work_log(db, world.worker, world.empresa_b, start_date=DENTRO_PASADO)
    token_a = _crear_token(client, world.worker, world.empresa_a)
    token_b = _crear_token(client, world.worker, world.empresa_b)

    body_a = _feed(client, token_a).text
    body_b = _feed(client, token_b).text

    assert _uid(turno_a) in body_a and _uid(turno_b) not in body_a
    assert _uid(turno_b) in body_b and _uid(turno_a) not in body_b


def test_feed_no_expone_importes_extra_data_ni_snapshot(client, db, world):
    """R-ACC-98, R-TUR-32, #128 (criterio 3): importes, extra_data y calculation_snapshot no aparecen en el ICS."""
    turno = make_work_log(
        db,
        world.worker,
        world.empresa_a,
        start_date=DENTRO_PASADO,
        net_amount=4242.17,
        extra_data={"nota": "EXTRA-9137-x"},
    )
    turno.gross_amount = Decimal("5151.23")
    turno.calculation_snapshot = {"marca": "SNAP-5566-y"}
    db.commit()
    token = _crear_token(client, world.worker, world.empresa_a)

    body = _feed(client, token).text

    assert _uid(turno) in body
    for secreto in ("4242.17", "5151.23", "EXTRA-9137-x", "SNAP-5566-y"):
        assert secreto not in body


# ---------------------------------------------------------------- 404 uniforme


def test_token_inventado_responde_404_con_cuerpo_y_cabeceras(client, world):
    """R-ACC-98, #128 (criterio 3): token inexistente -> 404 {"detail": "Not Found"} con cabeceras de feed."""
    resp = _feed(client, secrets.token_urlsafe(32))

    assert resp.status_code == 404
    assert resp.json() == NOT_FOUND_BODY
    assert resp.headers["cache-control"] == "private, no-store"
    assert resp.headers["referrer-policy"] == "no-referrer"


def test_token_con_formato_invalido_responde_404_igual(client, world):
    """R-ACC-98, #128 (criterio 3): un token fuera de formato responde 404 con el mismo cuerpo."""
    token_valido = _crear_token(client, world.worker, world.empresa_a)
    assert _feed(client, token_valido).status_code == 200  # control positivo: la ruta del feed existe

    resp = _feed(client, "a" * 129)

    assert resp.status_code == 404
    assert resp.json() == NOT_FOUND_BODY
    assert resp.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize(
    "caso",
    [
        pytest.param("revocado", id="revocado"),
        pytest.param("regenerado", id="regenerado"),
        pytest.param("usuario_inactivo", id="usuario_inactivo"),
        pytest.param("membresia_inactiva", id="membresia_inactiva"),
        pytest.param("empresa_suspendida", id="empresa_suspendida"),
    ],
)
def test_token_que_ya_no_sirve_responde_exactamente_como_inexistente(client, db, world, caso):
    """R-ACC-98, R-MEM-17, R-MEM-08, R-ACC-19, #128 (criterio 3): revocado, regenerado o con usuario/membresia/empresa inactivos -> 404 igual."""
    referencia = _firma(_feed(client, secrets.token_urlsafe(32)))
    token = _crear_token(client, world.worker, world.empresa_a)

    if caso == "revocado":
        as_user(client, world.worker, world.empresa_a)
        assert client.delete(ME).status_code == 204
    elif caso == "regenerado":
        _crear_token(client, world.worker, world.empresa_a)
    elif caso == "usuario_inactivo":
        world.worker.is_active = False
        db.commit()
    elif caso == "membresia_inactiva":
        world.membresia_a.is_active = False
        db.commit()
    else:
        world.empresa_a.is_active = False
        db.commit()

    resp = _feed(client, token)

    assert resp.status_code == 404
    assert _firma(resp) == referencia


def test_token_regenerado_sustituye_al_anterior(client, world):
    """R-ACC-99, R-ACC-97, #128 (criterio 3): tras un segundo POST el token anterior deja de servir y el nuevo sirve."""
    antiguo = _crear_token(client, world.worker, world.empresa_a)
    nuevo = _crear_token(client, world.worker, world.empresa_a)

    assert antiguo != nuevo
    assert _feed(client, antiguo).status_code == 404
    assert _feed(client, nuevo).status_code == 200


# ---------------------------------------------------------------- autenticacion y permisos


@pytest.mark.parametrize("metodo", ["get", "post", "delete"])
def test_me_sin_sesion_responde_401(client, world, metodo):
    """R-ACC-99, #128 (criterio 3): GET, POST y DELETE de /v2/me/calendar-feed exigen sesion."""
    client.cookies.clear()

    resp = getattr(client, metodo)(ME)

    assert resp.status_code == 401


@pytest.mark.parametrize("escenario", ["ver_como", "suplantacion"])
@pytest.mark.parametrize("metodo", ["post", "delete"])
def test_escrituras_en_ver_como_o_suplantacion_responden_403_sin_tocar_el_token(client, world, escenario, metodo):
    """R-ACC-99, R-ACC-66, #128 (criterio 3): POST y DELETE en "ver como" o suplantacion -> 403; el token previo sigue vivo."""
    token = _crear_token(client, world.worker, world.empresa_a)
    if escenario == "ver_como":
        as_user(client, world.pa, world.empresa_a, claims={"view_as": "manager"})
    else:
        as_user(
            client,
            world.worker,
            world.empresa_a,
            scope="impersonated",
            claims={"admin_user_id": str(world.pa.id)},
        )

    resp = getattr(client, metodo)(ME)

    assert resp.status_code == 403, resp.text
    assert _feed(client, token).status_code == 200


def test_sesion_sin_cid_responde_403(client, world):
    """R-ACC-99, R-ACC-33, #128 (criterio 3): sin empresa activa (claim cid) -> 403 en GET, POST y DELETE."""
    as_user(client, world.worker, None)

    respuestas = [client.get(ME), client.post(ME), client.delete(ME)]

    assert [r.status_code for r in respuestas] == [403, 403, 403]


def test_membresia_inactiva_en_la_empresa_responde_403(client, db, world):
    """R-ACC-99, R-MEM-08, #128 (criterio 3): sesion en una empresa donde la membresia esta inactiva -> 403."""
    world.membresia_a.is_active = False
    db.commit()
    as_user(client, world.worker, world.empresa_a)

    respuestas = [client.get(ME), client.post(ME), client.delete(ME)]

    assert [r.status_code for r in respuestas] == [403, 403, 403]


def test_delete_sin_token_responde_404(client, world):
    """R-ACC-99, #128 (criterio 3): revocar cuando no hay token -> 404."""
    as_user(client, world.worker, world.empresa_a)
    assert client.get(ME).json() == {"active": False, "created_at": None}  # control: sin token activo

    assert client.delete(ME).status_code == 404


def test_usuario_no_puede_revocar_el_token_de_otro(client, world):
    """R-ACC-99, R-ACC-97, #128 (criterio 3): el DELETE de X no borra el token de Y en la misma empresa."""
    token_otro = _crear_token(client, world.otro, world.empresa_a)
    as_user(client, world.worker, world.empresa_a)

    assert client.delete(ME).status_code == 404
    assert _feed(client, token_otro).status_code == 200


def test_company_id_en_query_y_body_se_ignora(client, db, world):
    """R-ACC-99, R-ACC-33, #128 (criterio 3): la empresa sale solo del claim cid; query y body con otra empresa no cuentan."""
    en_a = make_work_log(db, world.worker, world.empresa_a, start_date=DENTRO_PASADO)
    en_b = make_work_log(db, world.worker, world.empresa_b, start_date=DENTRO_PASADO)
    as_user(client, world.worker, world.empresa_a)

    resp = client.post(f"{ME}?company_id={world.empresa_b.id}", json={"company_id": str(world.empresa_b.id)})

    assert resp.status_code == 201, resp.text
    body = _feed(client, resp.json()["token"]).text
    assert _uid(en_a) in body
    assert _uid(en_b) not in body


def test_get_estado_sin_token_y_con_token_sin_exponer_el_token(client, world):
    """R-ACC-99, #128 (criterio 3): GET devuelve active y created_at, nunca el token."""
    as_user(client, world.worker, world.empresa_a)
    antes = client.get(ME)

    token = _crear_token(client, world.worker, world.empresa_a)
    as_user(client, world.worker, world.empresa_a)
    despues = client.get(ME)

    assert antes.status_code == 200
    assert antes.json() == {"active": False, "created_at": None}
    assert despues.status_code == 200
    assert despues.json()["active"] is True
    assert despues.json()["created_at"] is not None
    assert "token" not in despues.json()
    assert token not in despues.text


# ---------------------------------------------------------------- auditoria


def test_alta_y_revocacion_dejan_auditoria_sin_el_token(client, db, world):
    """R-AUD-33, R-AUD-34, R-ACC-99, #128 (criterio 3): POST y DELETE auditan con la accion del contrato y sin token ni hash."""
    token = _crear_token(client, world.worker, world.empresa_a)
    as_user(client, world.worker, world.empresa_a)
    assert client.delete(ME).status_code == 204

    creadas = db.query(models.AuditLog).filter(models.AuditLog.action == "calendar_feed.token_created").all()
    revocadas = db.query(models.AuditLog).filter(models.AuditLog.action == "calendar_feed.token_revoked").all()

    assert len(creadas) == 1
    assert len(revocadas) == 1
    for fila in creadas + revocadas:
        assert str(fila.company_id) == str(world.empresa_a.id)
        assert str(fila.actor_user_id) == str(world.worker.id)
        assert str(fila.target_user_id) == str(world.worker.id)
        contenido = " ".join(str(v) for v in (fila.old_value, fila.new_value, fila.extra_data, fila.reason))
        assert token not in contenido
        assert _sha256(token) not in contenido
