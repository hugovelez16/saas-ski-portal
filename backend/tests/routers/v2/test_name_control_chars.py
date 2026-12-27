"""Caracteres de control Unicode (categoria Cc) en nombre y apellido (#585).

Reglas: criterios 1 y 2 de #585. Se rechazan con 422 en los esquemas de entrada de usuario
(registro publico, alta, edicion admin y `/me`) y se eliminan en el alta con Google, donde no
se puede rechazar a un usuario que ya ha pasado por el proveedor. El nombre de la empresa
autonoma no contiene Cc (R-ACC-75, R-EMP-01 en docs/dominio/empresa.md).
"""

import secrets
import unicodedata

import email_utils
import main
import models
import pytest
from routers.v2 import auth_deps
from src.access.application.use_cases.auth.register_user import build_autonomous_company_name

from tests.factories import as_user, make_company, make_member, make_user
from tests.routers.v2.test_google_oauth import FakeGoogleProvider, _callback, _identity

REGISTER_URL = "/v2/auth/register"
ADMIN_USERS_URL = "/v2/admin/users"

# Caracteres Cc: NUL, salto de linea, tabulador, DEL y NEL (U+0085).
CONTROL_CHARS = [
    pytest.param("\x00", id="nul"),
    pytest.param("\n", id="lf"),
    pytest.param("\t", id="tab"),
    pytest.param("\x7f", id="del"),
    pytest.param("\x85", id="nel"),
]

# Posicion del caracter dentro del nombre: en medio, al principio y al final.
CONTROL_POSITIONS = [
    pytest.param("An{c}a", id="medio"),
    pytest.param("{c}Ana", id="inicio"),
    pytest.param("Ana{c}", id="final"),
]

NAME_FIELDS = ["first_name", "last_name"]


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _contains_cc(text: str | None) -> bool:
    return any(unicodedata.category(ch) == "Cc" for ch in (text or ""))


def _user_count(db, email: str) -> int:
    return db.query(models.User).filter(models.User.email == email).count()


@pytest.fixture
def world(db):
    company = make_company(db, name="Escuela Cc")
    pa = make_user(db, role="admin")
    worker = make_user(db)
    worker.first_name = "Pepe"
    worker.last_name = "Garcia"
    db.commit()
    make_member(db, worker, company, role="worker")
    return type("World", (), {"pa": pa, "company": company, "worker": worker})()


@pytest.fixture
def verification_mail(monkeypatch):
    """Captura correos de verificacion sin SMTP."""
    sent: list[dict] = []

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        sent.append({"email": email, "first_name": first_name, "token": token})

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)
    return sent


@pytest.fixture
def google():
    """Sustituye el adaptador real de Google por el doble durante el test (mismo patron que test_google_oauth)."""
    provider = FakeGoogleProvider()
    main.app.dependency_overrides[auth_deps.get_google_oauth_provider] = lambda: provider
    try:
        yield provider
    finally:
        main.app.dependency_overrides.pop(auth_deps.get_google_oauth_provider, None)


def _name_with_control(template: str, ch: str) -> str:
    return template.format(c=ch)


# --- Criterio 1: 422 en el registro publico ---


@pytest.mark.parametrize("template", CONTROL_POSITIONS)
@pytest.mark.parametrize("ch", CONTROL_CHARS)
@pytest.mark.parametrize("field", NAME_FIELDS)
def test_public_register_rejects_control_char_in_name_with_422(client, db, verification_mail, field, ch, template):
    """#585 criterio 1: RegisterIn rechaza Cc en cualquier posicion y no guarda nada."""
    email = f"cc_reg_{secrets.token_hex(4)}@vesotel.com"
    body = {
        "email": email,
        "password": _pw(),
        "first_name": "Ana",
        "last_name": "Lopez",
    }
    body[field] = _name_with_control(template, ch)

    resp = client.post(REGISTER_URL, json=body)

    assert resp.status_code == 422, resp.text
    assert _user_count(db, email) == 0
    assert verification_mail == []


# --- Criterio 1: 422 en alta, edicion admin y /me ---


@pytest.mark.parametrize("template", CONTROL_POSITIONS)
@pytest.mark.parametrize("ch", CONTROL_CHARS)
@pytest.mark.parametrize("field", NAME_FIELDS)
def test_admin_create_user_rejects_control_char_in_name_with_422(client, db, world, field, ch, template):
    """#585 criterio 1: UserCreateIn rechaza Cc y no crea el usuario."""
    as_user(client, world.pa)
    email = f"cc_alta_{secrets.token_hex(4)}@vesotel.com"
    body = {"email": email, "first_name": "Ana", "last_name": "Lopez", "send_email": False}
    body[field] = _name_with_control(template, ch)

    resp = client.post(ADMIN_USERS_URL, json=body)

    assert resp.status_code == 422, resp.text
    assert _user_count(db, email) == 0


@pytest.mark.parametrize("template", CONTROL_POSITIONS)
@pytest.mark.parametrize("ch", CONTROL_CHARS)
@pytest.mark.parametrize("field", NAME_FIELDS)
def test_admin_update_user_rejects_control_char_in_name_with_422(client, db, world, field, ch, template):
    """#585 criterio 1: UserUpdateIn rechaza Cc y el usuario conserva sus nombres."""
    as_user(client, world.pa)
    before = (world.worker.first_name, world.worker.last_name)
    body = {field: _name_with_control(template, ch)}

    resp = client.put(f"{ADMIN_USERS_URL}/{world.worker.id}", json=body)

    assert resp.status_code == 422, resp.text
    db.refresh(world.worker)
    assert (world.worker.first_name, world.worker.last_name) == before


@pytest.mark.parametrize("template", CONTROL_POSITIONS)
@pytest.mark.parametrize("ch", CONTROL_CHARS)
@pytest.mark.parametrize("field", NAME_FIELDS)
def test_put_me_rejects_control_char_in_name_with_422(client, db, world, field, ch, template):
    """#585 criterio 1: MyProfileUpdateIn rechaza Cc y el perfil no cambia.

    Nota: `/v2/me` solo expone PUT (routers/v2/me.py). No hay PATCH que probar.
    """
    as_user(client, world.worker, world.company)
    before = (world.worker.first_name, world.worker.last_name)
    body = {field: _name_with_control(template, ch)}

    resp = client.put("/v2/me", json=body)

    assert resp.status_code == 422, resp.text
    db.refresh(world.worker)
    assert (world.worker.first_name, world.worker.last_name) == before


# --- Criterio 1 (no regresion): nombres validos (tildes, Cf U+200D, null u omitido) siguen aceptandose ---


@pytest.mark.parametrize("first_name", ["Zoe", "Núñez", "Jose Maria", "Ana\u200dMaria"], ids=["ascii", "tildes", "compuesto", "zwj"])
def test_public_register_accepts_accents_and_format_chars(client, db, verification_mail, first_name):
    """#585 criterio 1: tildes y Cf (U+200D) no son Cc y se aceptan tal cual."""
    email = f"ok_reg_{secrets.token_hex(4)}@vesotel.com"
    resp = client.post(
        REGISTER_URL,
        json={"email": email, "password": _pw(), "first_name": first_name, "last_name": "Núñez"},
    )

    assert resp.status_code == 202, resp.text
    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.first_name == first_name
    assert user.last_name == "Núñez"


def test_admin_create_user_accepts_accents_format_chars_and_omitted_names(client, db, world):
    """#585 criterio 1: UserCreateIn acepta tildes, Cf y nombres omitidos (first_name y last_name None)."""
    as_user(client, world.pa)
    email_tildes = f"ok_alta_{secrets.token_hex(4)}@vesotel.com"
    email_omit = f"ok_alta_{secrets.token_hex(4)}@vesotel.com"

    resp_tildes = client.post(
        ADMIN_USERS_URL,
        json={"email": email_tildes, "first_name": "Iñaki\u200d", "last_name": "Ñúñez", "send_email": False},
    )
    resp_omit = client.post(ADMIN_USERS_URL, json={"email": email_omit, "send_email": False})

    assert resp_tildes.status_code == 200, resp_tildes.text
    assert resp_tildes.json()["last_name"] == "Ñúñez"
    assert resp_omit.status_code == 200, resp_omit.text
    assert not resp_omit.json()["first_name"]
    assert not resp_omit.json()["last_name"]


def test_admin_update_user_accepts_null_name(client, db, world):
    """#585 criterio 1: first_name null en UserUpdateIn sigue valido."""
    as_user(client, world.pa)

    resp = client.put(f"{ADMIN_USERS_URL}/{world.worker.id}", json={"first_name": None})

    assert resp.status_code == 200, resp.text


def test_put_me_accepts_accents_format_chars_and_null(client, db, world):
    """#585 criterio 1: MyProfileUpdateIn acepta tildes, Cf y null."""
    as_user(client, world.worker, world.company)

    resp_tildes = client.put("/v2/me", json={"first_name": "Zoë\u200d", "last_name": "Núñez"})
    assert resp_tildes.status_code == 200, resp_tildes.text
    db.refresh(world.worker)
    assert world.worker.first_name == "Zoë\u200d"
    assert world.worker.last_name == "Núñez"

    resp_null = client.put("/v2/me", json={"first_name": None, "last_name": None})
    assert resp_null.status_code == 200, resp_null.text


# --- Criterio 2: alta con Google elimina Cc sin rechazar ---


@pytest.mark.parametrize("ch", CONTROL_CHARS)
def test_google_callback_removes_control_chars_from_names(client, db, google, ch):
    """#585 criterio 2: given_name/family_name con Cc se limpian; el alta no se rechaza."""
    email = f"cc_google_{secrets.token_hex(4)}@vesotel.com"
    google.identity = _identity(email, first_name=f"Ju{ch}an", last_name=f"Pe{ch}rez")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.first_name == "Juan"
    assert user.last_name == "Perez"
    member = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).one()
    company = db.query(models.Company).filter(models.Company.id == member.company_id).one()
    assert company.name == "Empresa de Juan Perez"
    assert not _contains_cc(user.first_name)
    assert not _contains_cc(user.last_name)
    assert not _contains_cc(company.name)


def test_google_callback_example_from_criteria_removes_control_chars(client, db, google):
    """#585 criterio 2: "An\\x00a" -> "Ana" y "Lo\\npez" -> "Lopez"."""
    email = f"cc_google_{secrets.token_hex(4)}@vesotel.com"
    google.identity = _identity(email, first_name="An\x00a", last_name="Lo\npez")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.first_name == "Ana"
    assert user.last_name == "Lopez"


def test_google_callback_name_made_only_of_control_chars_is_empty(client, db, google):
    """#585 criterio 2: un nombre compuesto solo de Cc queda vacio y la empresa usa solo el otro."""
    email = f"cc_google_{secrets.token_hex(4)}@vesotel.com"
    google.identity = _identity(email, first_name="\x00\n", last_name="Lopez")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    user = db.query(models.User).filter(models.User.email == email).one()
    assert not user.first_name
    assert user.last_name == "Lopez"
    member = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).one()
    company = db.query(models.Company).filter(models.Company.id == member.company_id).one()
    assert company.name == "Empresa de Lopez"


def test_google_callback_both_names_only_control_chars_uses_default_company_name(client, db, google):
    """#585 criterio 2: ambos nombres vacios tras limpiar -> empresa "Empresa propia"."""
    email = f"cc_google_{secrets.token_hex(4)}@vesotel.com"
    google.identity = _identity(email, first_name="\x00", last_name="\x85\x7f")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    user = db.query(models.User).filter(models.User.email == email).one()
    assert not user.first_name
    assert not user.last_name
    member = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).one()
    company = db.query(models.Company).filter(models.Company.id == member.company_id).one()
    assert company.name == "Empresa propia"


# --- Criterio 2: build_autonomous_company_name elimina Cc ---


@pytest.mark.parametrize(
    "first_name, last_name, expected",
    [
        ("An\x00a", "Lo\npez", "Empresa de Ana Lopez"),
        ("\x00", "Lopez", "Empresa de Lopez"),
        ("Ana\x85", "Lopez\x00", "Empresa de Ana Lopez"),
        ("\x7f\x85", "\t", "Empresa propia"),
    ],
)
def test_build_autonomous_company_name_removes_control_chars(first_name, last_name, expected):
    """#585 criterio 2: el nombre de la empresa autonoma no contiene Cc aunque le lleguen."""
    name = build_autonomous_company_name(first_name, last_name)

    assert name == expected
    assert not _contains_cc(name)


@pytest.mark.parametrize("ch", CONTROL_CHARS)
def test_build_autonomous_company_name_has_no_control_char_for_any_cc(ch):
    """#585 criterio 2: cualquier Cc dentro de nombre o apellido se elimina."""
    name = build_autonomous_company_name(f"Ju{ch}an", f"Pe{ch}rez")

    assert name == "Empresa de Juan Perez"
    assert not _contains_cc(name)
