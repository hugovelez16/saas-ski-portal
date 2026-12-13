"""Pruebas HTTP del acceso con Google (#202: R-ACC-80, R-ACC-94, R-ACC-95, R-ACC-96, R-ACC-75, R-ACC-11, R-ACC-06, R-ACC-10, R-MEM-23).

El proveedor OAuth se sustituye por un doble configurable mediante `dependency_overrides`;
ningun test llama a Google.
"""

import secrets
from urllib.parse import parse_qs, unquote, urlsplit

import auth
import email_utils
import main
import models
import pytest
from routers.v2 import auth_deps
from src.access.domain.ports.oauth_provider_port import (
    GoogleIdentity,
    GoogleOAuthProviderPort,
    OAuthProviderError,
)

from tests.factories import as_user, make_company, make_member, make_user

GOOGLE_STATE_COOKIE = "google_oauth_state"
GOOGLE_NEXT_COOKIE = "google_oauth_next"
START_URL = "/v2/auth/google/start"
CALLBACK_URL = "/v2/auth/google/callback"


class FakeGoogleProvider(GoogleOAuthProviderPort):
    """Doble del puerto de Google: configurable en cada test."""

    def __init__(self):
        self.configured = True
        self.identity: GoogleIdentity | None = None
        self.error: Exception | None = None
        self.fetch_calls: list[str] = []

    def is_configured(self) -> bool:
        return self.configured

    def authorization_url(self, *, state: str) -> str:
        return f"https://accounts.example.test/auth?state={state}"

    async def fetch_identity(self, *, code: str) -> GoogleIdentity:
        self.fetch_calls.append(code)
        if self.error is not None:
            raise self.error
        return self.identity


@pytest.fixture
def google():
    """Sustituye el adaptador real de Google por el doble durante el test."""
    provider = FakeGoogleProvider()
    main.app.dependency_overrides[auth_deps.get_google_oauth_provider] = lambda: provider
    try:
        yield provider
    finally:
        main.app.dependency_overrides.pop(auth_deps.get_google_oauth_provider, None)


@pytest.fixture
def verification_mail(monkeypatch):
    """Captura correos de verificacion sin SMTP."""
    sent: list[dict] = []

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        sent.append({"email": email, "first_name": first_name, "token": token})

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)
    return sent


@pytest.fixture
def invitation_mail(monkeypatch):
    """Captura correos de invitacion sin SMTP."""
    sent: list[dict] = []

    async def _fake_send(email, *, company_name: str, inviter_name: str, token: str):
        sent.append({"email": str(email), "token": token})

    monkeypatch.setattr(email_utils, "send_company_invitation_email", _fake_send)
    return sent


def _rand_email(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(4)}@vesotel.com"


def _identity(
    email: str,
    *,
    verified: bool = True,
    first_name: str = "Ana",
    last_name: str = "Lopez",
    subject: str | None = None,
) -> GoogleIdentity:
    return GoogleIdentity(
        subject=subject if subject is not None else f"sub-{secrets.token_hex(8)}",
        email=email,
        email_verified=verified,
        first_name=first_name,
        last_name=last_name,
    )


def _start(client, next_path: str | None = None):
    params = {"next": next_path} if next_path is not None else None
    return client.get(START_URL, params=params, follow_redirects=False)


def _state_from_location(resp) -> str:
    query = parse_qs(urlsplit(resp.headers["location"]).query)
    return query["state"][0]


def _callback(client, *, code: str = "code-123", state: str | None, state_cookie: str | None = None, error: str | None = None):
    """Llama al callback con la cookie de state indicada (o sin cookie si state_cookie es None)."""
    client.cookies.clear()
    params: dict[str, str] = {}
    if code:
        params["code"] = code
    if state is not None:
        params["state"] = state
    if error is not None:
        params["error"] = error
    headers = {"Cookie": f"{GOOGLE_STATE_COOKIE}={state_cookie}"} if state_cookie is not None else {}
    return client.get(CALLBACK_URL, params=params, headers=headers, follow_redirects=False)


def _login_target(resp) -> str:
    """Devuelve path y query de la Location, para comparar con /login?... sin depender del host."""
    parts = urlsplit(resp.headers["location"])
    return f"{parts.path}?{parts.query}" if parts.query else parts.path


def _set_cookie_lines(resp, name: str) -> list[str]:
    return [raw for raw in resp.headers.get_list("set-cookie") if raw.startswith(f"{name}=")]


def _cookie_value(resp, name: str) -> str | None:
    """Valor no vacio de una cookie emitida por la respuesta, o None si no se emite o se borra."""
    for raw in _set_cookie_lines(resp, name):
        value = raw.partition("=")[2].split(";", 1)[0].strip('"')
        if value:
            return value
    return None


def _has_session_cookies(resp) -> bool:
    return _cookie_value(resp, "access_token") is not None and _cookie_value(resp, "refresh_token") is not None


def _link_sub(db, user, subject: str | None):
    """Fija el sub de Google de un usuario existente (R-ACC-95: la columna users.google_sub)."""
    user.google_sub = subject
    db.commit()


def _assert_state_cookies_cleared(resp):
    """R-ACC-80: el callback borra siempre las cookies temporales de OAuth."""
    for name in (GOOGLE_STATE_COOKIE, GOOGLE_NEXT_COOKIE):
        lines = _set_cookie_lines(resp, name)
        assert lines, f"{name} no se borra en la respuesta"
        assert all(line.partition("=")[2].split(";", 1)[0].strip('"') == "" for line in lines)


# --- Feature flag: proveedor no configurado ---


def test_start_returns_503_when_google_is_not_configured(client, google):
    """R-ACC-94, R-ACC-80: sin configuracion de Google el inicio responde 503 con detalle no vacio."""
    google.configured = False

    resp = _start(client)

    assert resp.status_code == 503
    assert resp.json()["detail"]
    assert not _set_cookie_lines(resp, GOOGLE_STATE_COOKIE)


def test_callback_returns_503_when_google_is_not_configured(client, google):
    """R-ACC-94, R-ACC-80: sin configuracion de Google el callback responde 503 y no consulta al proveedor."""
    google.configured = False

    resp = _callback(client, state="estado", state_cookie="estado")

    assert resp.status_code == 503
    assert google.fetch_calls == []


def test_public_register_still_returns_202_when_google_is_not_configured(client, db, google, verification_mail):
    """R-ACC-94, R-ACC-80, R-ACC-75: el alta por correo no depende de Google; sigue respondiendo 202."""
    google.configured = False
    email = _rand_email("sin_google")

    resp = client.post(
        "/v2/auth/register",
        json={"email": email, "password": f"Aa1-{secrets.token_urlsafe(12)}", "first_name": "Sin", "last_name": "Google"},
    )

    assert resp.status_code == 202, resp.text
    assert len(verification_mail) == 1
    assert db.query(models.User).filter(models.User.email == email).count() == 1


# --- Inicio del flujo: GET /v2/auth/google/start ---


def test_start_redirects_to_provider_with_state_cookie(client, google):
    """R-ACC-94, R-ACC-80: el inicio redirige a Google (302) y fija cookie HttpOnly con el mismo state de la URL."""
    resp = _start(client)

    assert resp.status_code == 302, resp.text
    assert resp.headers["location"].startswith("https://accounts.example.test/auth")
    state = _state_from_location(resp)
    assert state
    assert _cookie_value(resp, GOOGLE_STATE_COOKIE) == state
    assert any("httponly" in line.lower() for line in _set_cookie_lines(resp, GOOGLE_STATE_COOKIE))


def test_start_stores_safe_relative_next_in_cookie(client, google):
    """R-ACC-94, R-ACC-80: una ruta relativa segura en `next` se guarda para redirigir tras el login."""
    resp = _start(client, next_path="/clases/12")

    assert resp.status_code == 302, resp.text
    assert _cookie_value(resp, GOOGLE_NEXT_COOKIE) is not None
    assert unquote(_cookie_value(resp, GOOGLE_NEXT_COOKIE)) == "/clases/12"


@pytest.mark.parametrize("unsafe_next", ["https://evil.test", "//evil.test"])
def test_start_discards_unsafe_next_without_cookie(client, google, unsafe_next):
    """R-ACC-94, R-ACC-80: `next` absoluto o de host relativo (open redirect) no se guarda en cookie."""
    resp = _start(client, next_path=unsafe_next)

    assert resp.status_code == 302, resp.text
    assert _cookie_value(resp, GOOGLE_NEXT_COOKIE) is None


# --- Callback: validacion de state y error del proveedor ---


@pytest.mark.parametrize(
    "case",
    ["state_distinto", "sin_state_en_query", "sin_cookie"],
)
def test_callback_rejects_state_mismatch_or_missing_before_calling_google(client, db, google, case):
    """R-ACC-94, R-ACC-80: state que no coincide, ausente o sin cookie redirige a google_error=state sin llamar a Google."""
    email = _rand_email("csrf")
    google.identity = _identity(email)
    if case == "state_distinto":
        resp = _callback(client, state="estado-atacante", state_cookie="estado-legitimo")
    elif case == "sin_state_en_query":
        resp = _callback(client, state=None, state_cookie="estado-legitimo")
    else:
        resp = _callback(client, state="estado-legitimo", state_cookie=None)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=state"
    assert google.fetch_calls == []
    assert not _has_session_cookies(resp)
    assert db.query(models.User).filter(models.User.email == email).count() == 0


def test_callback_with_google_error_redirects_cancelled_without_fetching_identity(client, google):
    """R-ACC-94, R-ACC-80: si Google devuelve error (p. ej. access_denied) se redirige a google_error=cancelled."""
    state = secrets.token_urlsafe(24)

    resp = _callback(client, code=None, state=state, state_cookie=state, error="access_denied")

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=cancelled"
    assert google.fetch_calls == []
    assert not _has_session_cookies(resp)


def test_callback_maps_provider_failure_to_provider_error(client, db, google):
    """R-ACC-94, R-ACC-80: un fallo al obtener la identidad de Google redirige a google_error=provider sin sesion."""
    state = secrets.token_urlsafe(24)
    email = _rand_email("proveedor")
    google.identity = _identity(email)
    google.error = OAuthProviderError("token exchange failed")

    resp = _callback(client, code="code-123", state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=provider"
    assert google.fetch_calls == ["code-123"]
    assert not _has_session_cookies(resp)
    assert db.query(models.User).filter(models.User.email == email).count() == 0


# --- Alta nueva por Google (R-ACC-75, R-ACC-10) ---


def test_callback_creates_verified_user_with_autonomous_company_and_session(client, db, google, verification_mail):
    """R-ACC-95, R-ACC-75, R-ACC-11, R-ACC-06, R-ACC-10, R-MEM-23: alta nueva por Google crea usuario verificado, empresa autonoma (sin plan, membresia worker) y sesion."""
    email_lower = _rand_email("nuevo_google")
    google.identity = _identity(email_lower.upper(), first_name="Laura", last_name="Gomez")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/"
    assert _has_session_cookies(resp)
    assert any("httponly" in line.lower() for line in _set_cookie_lines(resp, "access_token"))
    assert any("httponly" in line.lower() for line in _set_cookie_lines(resp, "refresh_token"))
    _assert_state_cookies_cleared(resp)

    user = db.query(models.User).filter(models.User.email == email_lower).one()
    assert user.role == models.UserRole.user
    assert user.is_active is True
    assert user.email_verified_at is not None

    memberships = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).all()
    assert len(memberships) == 1
    member = memberships[0]
    assert member.role == models.CompanyRole.worker
    assert member.is_active is True

    companies = db.query(models.Company).filter(models.Company.id == member.company_id).all()
    assert len(companies) == 1
    company = companies[0]
    assert company.name == "Empresa de Laura Gomez"
    assert company.is_managed is False
    assert company.is_active is True

    audit_rows = (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == "user.registered", models.AuditLog.target_user_id == user.id)
        .all()
    )
    assert len(audit_rows) == 1

    # R-ACC-75: Google ya verifica el correo; no se genera token ni se envia correo de verificacion.
    assert db.query(models.EmailVerificationToken).filter(models.EmailVerificationToken.user_id == user.id).count() == 0
    assert verification_mail == []


def test_repeated_google_callback_with_same_identity_does_not_duplicate_account(client, db, google):
    """R-ACC-95, R-ACC-96, R-ACC-75: repetir el login con la misma identidad no crea segunda cuenta ni segunda empresa."""
    email = _rand_email("repite_google")
    google.identity = _identity(email)
    companies_before = db.query(models.Company).count()

    first_state = secrets.token_urlsafe(24)
    first = _callback(client, state=first_state, state_cookie=first_state)
    second_state = secrets.token_urlsafe(24)
    second = _callback(client, state=second_state, state_cookie=second_state)

    assert first.status_code == 302, first.text
    assert second.status_code == 302, second.text
    assert _has_session_cookies(second)
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == email).count() == 1
    user = db.query(models.User).filter(models.User.email == email).one()
    assert db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).count() == 1
    assert db.query(models.Company).count() == companies_before + 1


def test_callback_new_account_stores_google_sub_of_identity(client, db, google, verification_mail):
    """R-ACC-95, R-ACC-96 (#272): el alta nueva por Google guarda el sub de la identidad en users.google_sub."""
    email = _rand_email("alta_sub")
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _has_session_cookies(resp)
    db.expire_all()
    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.google_sub == google.identity.subject


# --- Usuario existente ---


def test_callback_sets_session_hint_for_full_google_session(client, db, google):
    """Issue #436: el login con Google con sesion completa fija session_hint=1 (no HttpOnly, Secure, SameSite=Lax)."""
    email = _rand_email("hint_google")
    make_user(db, email=email, email_verified=True)
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _has_session_cookies(resp)
    hint_lines = _set_cookie_lines(resp, "session_hint")
    assert len(hint_lines) == 1, hint_lines
    raw = hint_lines[0]
    assert raw.partition("=")[2].split(";", 1)[0] == "1"
    lowered = raw.lower()
    assert "secure" in lowered and "samesite=lax" in lowered and "path=/" in lowered
    assert "httponly" not in lowered


def test_callback_logs_in_existing_verified_user_without_creating_company(client, db, google):
    """R-ACC-96, R-ACC-75: usuario existente verificado entra; no se crea empresa nueva."""
    email = _rand_email("existente_ok")
    user = make_user(db, email=email, email_verified=True)
    companies_before = db.query(models.Company).count()
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _has_session_cookies(resp)
    assert db.query(models.Company).count() == companies_before
    assert db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).count() == 0


def test_callback_rejects_existing_unverified_user_with_account_unverified(client, db, google):
    """R-ACC-96, R-ACC-75, R-ACC-10: usuario existente sin verificar no entra, no se modifica ni se duplica."""
    email = _rand_email("existente_sin_verificar")
    user = make_user(db, email=email, email_verified=False)
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=account_unverified"
    assert not _has_session_cookies(resp)
    assert _cookie_value(resp, "access_token") is None
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == email).count() == 1
    refreshed = db.query(models.User).filter(models.User.id == user.id).one()
    assert refreshed.email_verified_at is None


def test_callback_rejects_unverified_google_email_without_creating_user(client, db, google):
    """R-ACC-95, R-ACC-75: si Google no confirma el correo se rechaza con google_email_unverified y no se crea usuario."""
    email = _rand_email("google_no_verificado")
    google.identity = _identity(email, verified=False)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=google_email_unverified"
    assert not _has_session_cookies(resp)
    assert db.query(models.User).filter(models.User.email == email).count() == 0


def test_callback_rejects_identity_without_sub_without_creating_user(client, db, google):
    """R-ACC-95 (#272): sin `sub` no se puede ligar la cuenta; se rechaza con google_error=provider y no se crea usuario."""
    email = _rand_email("google_sin_sub")
    google.identity = _identity(email, subject=" ")
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=provider"
    assert not _has_session_cookies(resp)
    assert db.query(models.User).filter(models.User.email == email).count() == 0


def test_callback_rejects_suspended_user_with_suspended_error(client, db, google):
    """R-ACC-96, R-ACC-10: usuario suspendido (is_active False) no obtiene sesion y recibe google_error=suspended."""
    email = _rand_email("suspendido")
    make_user(db, email=email, is_active=False, email_verified=True)
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=suspended"
    assert not _has_session_cookies(resp)


def test_callback_with_2fa_returns_provisional_token_without_refresh(client, db, google):
    """R-ACC-96, R-ACC-10, R-ACC-80: usuario con 2FA recibe google_2fa=1, cookie provisional y sin refresh_token."""
    email = _rand_email("con_2fa")
    user = make_user(db, email=email, email_verified=True)
    user.is_2fa_enabled = True
    user.otp_secret = auth.encrypt_secret(secrets.token_urlsafe(20))
    db.commit()
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp).startswith("/login?google_2fa=1")
    assert _cookie_value(resp, "access_token") is not None
    assert _cookie_value(resp, "refresh_token") is None
    _assert_state_cookies_cleared(resp)


def test_callback_with_2fa_keeps_next_in_login_redirect(client, db, google):
    """R-ACC-96, R-ACC-80: con 2FA y `next` guardado, la redireccion a /login conserva `next` urlencoded."""
    email = _rand_email("con_2fa_next")
    user = make_user(db, email=email, email_verified=True)
    user.is_2fa_enabled = True
    user.otp_secret = auth.encrypt_secret(secrets.token_urlsafe(20))
    db.commit()
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)
    client.cookies.clear()
    client.cookies.set(GOOGLE_STATE_COOKIE, state)
    client.cookies.set(GOOGLE_NEXT_COOKIE, "/clases/12")

    resp = client.get(CALLBACK_URL, params={"code": "code-123", "state": state}, follow_redirects=False)

    assert resp.status_code == 302, resp.text
    target = _login_target(resp)
    assert target.startswith("/login?google_2fa=1")
    assert "next=" in target
    assert unquote(parse_qs(urlsplit(target).query)["next"][0]) == "/clases/12"
    assert _cookie_value(resp, "refresh_token") is None


def test_callback_links_sub_to_verified_account_without_sub_and_accepts_it_again(client, db, google):
    """R-ACC-96, R-ACC-95 (#272): cuenta verificada y activa sin sub guarda el sub en el primer acceso valido; el segundo acceso con ese sub tambien entra."""
    email = _rand_email("liga_primera_vez")
    user = make_user(db, email=email, email_verified=True)
    assert user.google_sub is None
    identity = _identity(email)
    google.identity = identity

    first_state = secrets.token_urlsafe(24)
    first = _callback(client, state=first_state, state_cookie=first_state)

    assert first.status_code == 302, first.text
    assert _has_session_cookies(first)
    db.expire_all()
    assert db.query(models.User).filter(models.User.id == user.id).one().google_sub == identity.subject

    second_state = secrets.token_urlsafe(24)
    second = _callback(client, state=second_state, state_cookie=second_state)

    assert second.status_code == 302, second.text
    assert _has_session_cookies(second)
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == email).count() == 1
    assert db.query(models.User).filter(models.User.id == user.id).one().google_sub == identity.subject


def test_callback_rejects_identity_with_other_sub_for_linked_account(client, db, google):
    """R-ACC-95, R-ACC-96 (#272): cuenta ya ligada a un sub; otra identidad con el mismo correo y distinto sub responde google_account_mismatch sin sesion y sin cambiar el sub."""
    email = _rand_email("sub_distinto")
    linked_sub = f"sub-{secrets.token_hex(8)}"
    user = make_user(db, email=email, email_verified=True)
    _link_sub(db, user, linked_sub)
    google.identity = _identity(email)  # sub aleatorio, distinto del ligado
    assert google.identity.subject != linked_sub
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=google_account_mismatch"
    assert not _has_session_cookies(resp)
    assert _cookie_value(resp, "access_token") is None
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == email).count() == 1
    assert db.query(models.User).filter(models.User.id == user.id).one().google_sub == linked_sub


@pytest.mark.parametrize("otra_cuenta_existe", [False, True])
def test_callback_rejects_sub_already_linked_to_other_email(client, db, google, otra_cuenta_existe):
    """R-ACC-95, R-ACC-96 (#272): un sub ya ligado a otra cuenta, con otro correo, responde google_account_mismatch; no crea cuenta nueva ni liga la existente."""
    subject = f"sub-{secrets.token_hex(8)}"
    owner = make_user(db, email=_rand_email("dueno_sub"), email_verified=True)
    _link_sub(db, owner, subject)
    other_email = _rand_email("otro_correo")
    if otra_cuenta_existe:
        make_user(db, email=other_email, email_verified=True)
    google.identity = _identity(other_email, subject=subject)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == "/login?google_error=google_account_mismatch"
    assert not _has_session_cookies(resp)
    db.expire_all()
    assert db.query(models.User).filter(models.User.email == other_email).count() == (1 if otra_cuenta_existe else 0)
    if otra_cuenta_existe:
        assert db.query(models.User).filter(models.User.email == other_email).one().google_sub is None
    assert db.query(models.User).filter(models.User.id == owner.id).one().google_sub == subject


@pytest.mark.parametrize("caso", ["sin_verificar", "suspendida"])
def test_callback_does_not_link_sub_to_unverified_or_suspended_account(client, db, google, caso):
    """R-ACC-96, R-ACC-95 (#272): cuenta existente sin verificar o suspendida no entra y no guarda el sub de Google."""
    email = _rand_email(f"no_liga_{caso}")
    if caso == "sin_verificar":
        user = make_user(db, email=email, email_verified=False)
        expected_target = "/login?google_error=account_unverified"
    else:
        user = make_user(db, email=email, is_active=False, email_verified=True)
        expected_target = "/login?google_error=suspended"
    google.identity = _identity(email)
    state = secrets.token_urlsafe(24)

    resp = _callback(client, state=state, state_cookie=state)

    assert resp.status_code == 302, resp.text
    assert _login_target(resp) == expected_target
    assert not _has_session_cookies(resp)
    db.expire_all()
    assert db.query(models.User).filter(models.User.id == user.id).one().google_sub is None


# --- Regresion de integracion: invitacion de otra empresa tras alta publica ---


def test_registered_user_accepting_invitation_from_other_company_has_two_worker_memberships(
    client, db, verification_mail, invitation_mail
):
    """R-ACC-06, R-ACC-11, R-MEM-23, R-ACC-75: alta publica, verificacion y aceptacion de invitacion ajena dejan dos membresias worker.

    Este test no depende de la implementacion de Google: ejercita el flujo existente.
    """
    school = make_company(db, name="Escuela Costa Norte", is_managed=True)
    manager = make_user(db, email=_rand_email("gerente_costa"))
    make_member(db, manager, school, role="manager")
    invited_email = _rand_email("invitado_costa")

    as_user(client, manager, school)
    invite = client.post(f"/v2/companies/{school.id}/invitations", json={"email": invited_email})
    assert invite.status_code in (200, 201, 202), invite.text
    invite_token = invitation_mail[-1]["token"]

    client.cookies.clear()
    password = f"Aa1-{secrets.token_urlsafe(12)}"
    reg = client.post(
        "/v2/auth/register",
        json={"email": invited_email, "password": password, "first_name": "Ines", "last_name": "Mora"},
    )
    assert reg.status_code == 202, reg.text
    assert client.post("/v2/auth/verify-email", json={"token": verification_mail[-1]["token"]}).status_code == 200

    login = client.post("/v2/auth/token", data={"username": invited_email, "password": password})
    assert login.status_code == 200, login.text
    access_cookie = next(
        raw.partition("=")[2].split(";", 1)[0]
        for raw in login.headers.get_list("set-cookie")
        if raw.startswith("access_token=")
    )
    client.cookies.set("access_token", access_cookie)

    accepted = client.post("/v2/invitations/accept", json={"token": invite_token})
    assert accepted.status_code == 200, accepted.text

    user = db.query(models.User).filter(models.User.email == invited_email).one()
    active = (
        db.query(models.CompanyMember)
        .filter(models.CompanyMember.user_id == user.id, models.CompanyMember.is_active.is_(True))
        .all()
    )
    assert len(active) == 2
    assert all(m.role == models.CompanyRole.worker for m in active)
    company_ids = {m.company_id for m in active}
    assert school.id in company_ids
    own_companies = db.query(models.Company).filter(models.Company.id.in_(company_ids), models.Company.is_managed.is_(False)).all()
    assert len(own_companies) == 1


def test_google_sign_in_sets_has_password_false_for_new_user_and_keeps_true_for_existing(client, db, google):
    """#401: el alta con Google marca has_password=false; enlazar cuenta existente con clave la conserva en true."""
    new_email = _rand_email("google_nuevo")
    sub_new = f"sub-{secrets.token_hex(8)}"
    google.identity = _identity(new_email, subject=sub_new)
    resp_start = _start(client)
    state = _state_from_location(resp_start)
    resp_cb = _callback(client, state=state, state_cookie=state)
    assert resp_cb.status_code in (302, 307), resp_cb.text
    created = db.query(models.User).filter(models.User.email == new_email).one()
    assert created.has_password is False

    existing_email = _rand_email("existente")
    existing = make_user(db, email=existing_email, password=f"Aa1-{secrets.token_urlsafe(12)}", has_password=True)
    sub_existing = f"sub-{secrets.token_hex(8)}"
    google.identity = _identity(existing_email, subject=sub_existing)
    resp_start_2 = _start(client)
    state_2 = _state_from_location(resp_start_2)
    resp_cb_2 = _callback(client, state=state_2, state_cookie=state_2)
    assert resp_cb_2.status_code in (302, 307), resp_cb_2.text
    db.refresh(existing)
    assert existing.has_password is True
    assert existing.google_sub == sub_existing
