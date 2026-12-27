"""Pruebas HTTP del cambio de contrasena obligatorio (#535).

Regla R-ACC-107 (docs/dominio/acceso.md): con `users.must_change_password = true`, `auth.get_verified_user`
responde 403 a toda ruta salvo `GET /v2/me`, `POST /v2/me/change-password`, `POST /v2/me/password-setup-email`,
`POST /v2/auth/refresh-token` y `POST /v2/auth/logout`. Los tokens con `scope="impersonated"` no quedan
bloqueados por el flag del usuario suplantado (R-ACC-66: siguen en solo lectura).
"""

import secrets

import auth
import email_utils
import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

# Detalle literal de R-ACC-107 y de la suplantacion de solo lectura (R-ACC-66). Se escriben aqui a proposito
# para que el test falle si cambia el texto que ve el cliente.
MSG_CAMBIO_CONTRASENA = "Debes cambiar tu contrasena antes de continuar"
MSG_SUPLANTACION_SOLO_LECTURA = "Modo suplantacion de solo lectura: sal de la suplantacion para modificar datos"


def _password() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _usuario_con_flag(
    db,
    *,
    role: str = "user",
    password: str | None = None,
    has_password: bool = True,
    google: bool = False,
) -> models.User:
    """Usuario con `must_change_password=true`. La fabrica `make_user` no acepta ese campo."""
    user = make_user(
        db,
        role=role,
        password=password or _password(),
        has_password=has_password,
        google_sub=f"sub-{secrets.token_hex(8)}" if google else None,
    )
    user.must_change_password = True
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def empresa(db):
    return make_company(db, name="Escuela Cambio")


# R-ACC-107: la ruta de negocio responde 403 con el detalle exacto mientras el flag este activo.
def test_work_logs_responde_403_con_flag_activo(client, db, empresa):
    user = _usuario_con_flag(db)
    make_member(db, user, empresa)
    as_user(client, user, empresa)

    resp = client.get("/v2/work-logs")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_CAMBIO_CONTRASENA


# R-ACC-107: sin el flag la misma ruta responde 200 (control del caso anterior).
def test_work_logs_responde_200_sin_flag(client, db, empresa):
    user = make_user(db)
    make_member(db, user, empresa)
    as_user(client, user, empresa)

    resp = client.get("/v2/work-logs")

    assert resp.status_code == 200, resp.text


# R-ACC-107: otras rutas de negocio (distinto metodo, auth, admin) tambien quedan bloqueadas.
@pytest.mark.parametrize(
    ("metodo", "ruta", "cuerpo", "rol"),
    [
        pytest.param("PUT", "/v2/me", {"first_name": "Nuevo"}, "user", id="put-me"),
        pytest.param("GET", "/v2/auth/sessions", None, "user", id="get-sessions"),
        pytest.param("POST", "/v2/auth/switch-scope", "EMPRESA", "user", id="switch-scope"),
        pytest.param("POST", "/v2/auth/2fa/setup", None, "user", id="2fa-setup"),
        pytest.param("GET", "/v2/admin/users", None, "admin", id="admin-users-pa"),
    ],
)
def test_rutas_de_negocio_bloqueadas_con_flag(client, db, empresa, metodo, ruta, cuerpo, rol):
    # R-ACC-107: mismo detalle para cualquier ruta fuera de la lista de excepciones.
    user = _usuario_con_flag(db, role=rol)
    if rol == "user":
        # Membresia activa: sin el flag la ruta debe responder por su propia logica, no por falta de acceso.
        make_member(db, user, empresa)
    if cuerpo == "EMPRESA":
        cuerpo = {"company_id": str(empresa.id)}
    as_user(client, user)

    resp = client.request(metodo, ruta, json=cuerpo)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_CAMBIO_CONTRASENA


# R-ACC-107: GET /v2/me sigue accesible y expone el flag para que el cliente muestre el aviso.
def test_get_me_permitido_y_expone_flag(client, db):
    user = _usuario_con_flag(db)
    as_user(client, user)

    resp = client.get("/v2/me")

    assert resp.status_code == 200, resp.text
    assert resp.json()["must_change_password"] is True


# R-ACC-107: el refresco de sesion es ruta de excepcion y no exige cambiar la contrasena antes.
def test_refresh_token_permitido_con_flag(client, db):
    user = _usuario_con_flag(db)
    refresh = auth.create_refresh_token({"sub": str(user.id)})
    auth.create_session(db, str(user.id), refresh)
    client.cookies.clear()
    client.cookies.set("refresh_token", refresh)

    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text


# R-ACC-107: el cierre de sesion es ruta de excepcion y no queda bloqueado por el flag.
def test_logout_permitido_con_flag(client, db):
    user = _usuario_con_flag(db)
    refresh = auth.create_refresh_token({"sub": str(user.id)})
    auth.create_session(db, str(user.id), refresh)
    as_user(client, user)
    client.cookies.set("refresh_token", refresh)

    resp = client.post("/v2/auth/logout")

    assert resp.status_code == 200, resp.text


# R-ACC-107: usuario sin contrasena propia (alta por Google) puede pedir el correo de primera contrasena.
def test_password_setup_email_permitido_con_flag(client, db, monkeypatch):
    enviados: list[str] = []

    async def _capturar_correo(email, token):
        enviados.append(str(email))

    monkeypatch.setattr(email_utils, "send_password_setup_email", _capturar_correo)
    user = _usuario_con_flag(db, has_password=False, google=True)
    as_user(client, user)

    resp = client.post("/v2/me/password-setup-email")

    assert resp.status_code == 200, resp.text
    assert enviados == [user.email]


# R-ACC-107: al cambiar la contrasena se levanta el flag y el mismo token ya accede a rutas de negocio.
def test_cambio_de_contrasena_libera_mismo_token(client, db, empresa):
    actual, nueva = _password(), _password()
    user = _usuario_con_flag(db, password=actual)
    make_member(db, user, empresa)
    as_user(client, user, empresa)

    cambio = client.post("/v2/me/change-password", json={"current_password": actual, "new_password": nueva})
    negocio = client.get("/v2/work-logs")

    assert cambio.status_code == 200, cambio.text
    assert negocio.status_code == 200, negocio.text
    db.refresh(user)
    assert user.must_change_password is False


# R-ACC-107: si la clave actual es incorrecta el cambio falla con 400 y el flag sigue bloqueando.
def test_clave_actual_incorrecta_mantiene_bloqueo(client, db, empresa):
    user = _usuario_con_flag(db)
    make_member(db, user, empresa)
    as_user(client, user, empresa)

    cambio = client.post(
        "/v2/me/change-password",
        json={"current_password": _password(), "new_password": _password()},
    )
    negocio = client.get("/v2/work-logs")

    assert cambio.status_code == 400, cambio.text
    assert cambio.json()["detail"] == "Incorrect current password"
    assert negocio.status_code == 403, negocio.text
    assert negocio.json()["detail"] == MSG_CAMBIO_CONTRASENA
    db.refresh(user)
    assert user.must_change_password is True


# R-ACC-107 y R-ACC-66: en suplantacion el flag del usuario suplantado no bloquea; sigue en solo lectura.
def test_suplantacion_no_bloqueada_por_flag_del_suplantado(client, db, empresa):
    pa = make_user(db, role="admin")
    suplantado = _usuario_con_flag(db)
    make_member(db, suplantado, empresa)
    as_user(
        client,
        suplantado,
        empresa,
        scope="impersonated",
        claims={"admin_user_id": str(pa.id)},
    )

    lectura = client.get("/v2/work-logs")
    escritura = client.post(
        "/v2/me/change-password",
        json={"current_password": _password(), "new_password": _password()},
    )

    assert lectura.status_code == 200, lectura.text
    assert escritura.status_code == 403, escritura.text
    assert escritura.json()["detail"] == MSG_SUPLANTACION_SOLO_LECTURA


# R-ACC-107 y R-ACC-47: "ver como" sigue en solo lectura; el PA sale cerrando sesion.
def test_ver_como_con_flag_no_cambia_contrasena_pero_puede_cerrar_sesion(client, db, empresa):
    pa = _usuario_con_flag(db, role="admin")
    as_user(client, pa, empresa, claims={"view_as": "worker"})

    cambio = client.post(
        "/v2/me/change-password",
        json={"current_password": _password(), "new_password": _password()},
    )
    lectura = client.get("/v2/work-logs")
    salida = client.post("/v2/auth/logout")

    assert cambio.status_code == 403, cambio.text
    assert lectura.json()["detail"] == MSG_CAMBIO_CONTRASENA
    assert salida.status_code == 200, salida.text


# R-ACC-107: prueba unitaria de la guarda. La importacion va dentro de cada test para no romper la coleccion.
@pytest.mark.parametrize(
    ("ruta", "metodo"),
    [
        pytest.param("/api/v2/me", "GET", id="prefijo-api-get-me"),
        pytest.param("/v2/me", "GET", id="get-me"),
    ],
)
def test_guarda_permite_ruta_de_excepcion(ruta, metodo):
    from access_policy import assert_password_change_done

    assert_password_change_done(True, None, metodo, ruta)


# R-ACC-107: la guarda bloquea cualquier ruta que no sea exacta (sin coincidencias por prefijo).
@pytest.mark.parametrize(
    ("ruta", "metodo"),
    [
        pytest.param("/v2/me/otra", "GET", id="subruta-me"),
        pytest.param("/v2/men", "GET", id="prefijo-parcial"),
    ],
)
def test_guarda_bloquea_rutas_que_no_son_excepcion(ruta, metodo):
    from access_policy import PolicyError, assert_password_change_done

    with pytest.raises(PolicyError) as error:
        assert_password_change_done(True, None, metodo, ruta)

    assert error.value.status_code == 403
    assert error.value.detail == MSG_CAMBIO_CONTRASENA
