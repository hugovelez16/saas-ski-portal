"""Pruebas HTTP de autenticacion en la API v2 (`/v2/auth/...`), imports ADR-0006 y gateway (#198)."""

import ast
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import auth
import email_utils
import models
import pyotp
import pytest

from tests.factories import as_user, make_company, make_member, make_user

BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_DIR = BACKEND_DIR.parent


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _cookie_header(resp, name: str) -> str | None:
    for raw in resp.headers.get_list("set-cookie"):
        key, _, rest = raw.partition("=")
        if key.strip() == name:
            return rest.split(";", 1)[0]
    return None


def _has_cookie_attrs(resp, name: str) -> bool:
    for raw in resp.headers.get_list("set-cookie"):
        if raw.startswith(f"{name}="):
            lower = raw.lower()
            return "httponly" in lower and "samesite=lax" in lower and "secure" in lower
    return False


# --- /v2/auth/dev-status y /v2/auth/dev-login ---


def test_dev_status_disabled_and_enabled(client, monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("DEV_LOGIN_BYPASS", raising=False)

    off = client.get("/v2/auth/dev-status")
    assert off.status_code == 200
    assert off.json() == {"dev_bypass": False, "email": None}

    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEV_LOGIN_BYPASS", "true")
    monkeypatch.setenv("DEV_ADMIN_EMAIL", "dev@vesotel.com")
    on = client.get("/v2/auth/dev-status")
    assert on.status_code == 200
    assert on.json() == {"dev_bypass": True, "email": "dev@vesotel.com"}


def test_dev_login_forbidden_outside_dev_and_ok_in_dev(client, db, monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("DEV_LOGIN_BYPASS", raising=False)
    assert client.post("/v2/auth/dev-login").status_code == 403

    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEV_LOGIN_BYPASS", "true")
    monkeypatch.setenv("DEV_ADMIN_EMAIL", "dev-admin@vesotel.com")
    monkeypatch.setenv("DEV_ADMIN_PASSWORD", _pw())
    resp = client.post("/v2/auth/dev-login")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}
    assert _cookie_header(resp, "access_token")
    assert _cookie_header(resp, "refresh_token")
    assert _has_cookie_attrs(resp, "access_token")


# --- /v2/auth/token y /v2/auth/verify-2fa ---


def test_login_token_issues_cookies_and_rejects_bad_password(client, db):
    pw = _pw()
    user = make_user(db, password=pw)
    company = make_company(db)
    make_member(db, user, company, role="worker")

    bad = client.post("/v2/auth/token", data={"username": user.email, "password": _pw()})
    assert bad.status_code == 401
    assert bad.headers.get("www-authenticate") == "Bearer"

    ok = client.post("/v2/auth/token", data={"username": user.email, "password": pw, "company_id": str(company.id)})
    assert ok.status_code == 200, ok.text
    assert ok.json()["requires_2fa"] is False
    assert _has_cookie_attrs(ok, "access_token")
    assert _has_cookie_attrs(ok, "refresh_token")


def test_login_with_2fa_and_verify_2fa_flow(client, db, fake_redis):
    pw = _pw()
    secret = pyotp.random_base32()
    user = make_user(db, password=pw)
    user.is_2fa_enabled = True
    user.otp_secret = auth.encrypt_secret(secret)
    company = make_company(db)
    make_member(db, user, company, role="manager")
    db.commit()

    step1 = client.post("/v2/auth/token", data={"username": user.email, "password": pw})
    assert step1.status_code == 200
    assert step1.json()["requires_2fa"] is True
    pending = _cookie_header(step1, "access_token")
    assert pending
    assert _cookie_header(step1, "refresh_token") is None
    pending_jti = auth.jwt.decode(pending, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])["jti"]

    client.cookies.clear()
    client.cookies.set("access_token", pending)
    step2 = client.post("/v2/auth/verify-2fa", json={"code": pyotp.TOTP(secret).now(), "company_id": str(company.id)})
    assert step2.status_code == 200, step2.text
    assert step2.json()["requires_2fa"] is False
    assert fake_redis.store.get(f"bl_{pending_jti}") == "1"
    final_access = _cookie_header(step2, "access_token")
    assert final_access and _cookie_header(step2, "refresh_token")
    payload = auth.jwt.decode(final_access, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
    assert payload["cid"] == str(company.id)


# --- /v2/auth/refresh-token y /v2/auth/logout ---


def test_refresh_token_and_logout_flow(client, db):
    pw = _pw()
    user = make_user(db, password=pw)
    login = client.post("/v2/auth/token", data={"username": user.email, "password": pw})
    access = _cookie_header(login, "access_token")
    refresh = _cookie_header(login, "refresh_token")

    client.cookies.clear()
    client.cookies.set("refresh_token", refresh)
    refreshed = client.post("/v2/auth/refresh-token")
    assert refreshed.status_code == 200
    assert refreshed.json() == {"access_token": "cookie", "token_type": "bearer"}
    assert _cookie_header(refreshed, "access_token")

    client.cookies.clear()
    client.cookies.set("access_token", access)
    client.cookies.set("refresh_token", refresh)
    logged_out = client.post("/v2/auth/logout")
    assert logged_out.status_code == 200

    client.cookies.clear()
    client.cookies.set("refresh_token", refresh)
    assert client.post("/v2/auth/refresh-token").status_code == 401


# --- /v2/auth/2fa/* ---


def test_2fa_setup_activate_and_disable_via_http(client, db, fake_redis):
    user = make_user(db)
    as_user(client, user)
    session = models.UserSession(
        user_id=user.id,
        refresh_token_hash=auth.hash_refresh_token(secrets.token_urlsafe(16)),
        is_active=True,
    )
    db.add(session)
    db.commit()

    setup_resp = client.post("/v2/auth/2fa/setup")
    assert setup_resp.status_code == 200, setup_resp.text
    body = setup_resp.json()
    assert "secret" in body and body["qr_code_uri"].startswith("otpauth://totp/")

    activate_resp = client.post("/v2/auth/2fa/activate", json={"code": pyotp.TOTP(body["secret"]).now()})
    assert activate_resp.status_code == 200
    assert client.post("/v2/auth/2fa/setup").status_code == 409

    # Usar otro codigo valido en ventana o simular codigo diferente con replay limpio
    fake_redis.store.pop(f"2fa_used_{user.id}_{pyotp.TOTP(body['secret']).now()}", None)
    disable_resp = client.post("/v2/auth/2fa/disable", json={"code": pyotp.TOTP(body["secret"]).now()})
    assert disable_resp.status_code == 200
    db.refresh(user)
    db.refresh(session)
    assert user.is_2fa_enabled is False
    # Desactivar propio 2FA no revoca sesiones activas (solo el reset admin lo hace)
    assert session.is_active is True


# --- /v2/auth/sessions ---


def test_sessions_list_and_revoke(client, db):
    user = make_user(db)
    other = make_user(db)
    active = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}), device_name="Chrome")
    expired = auth.create_session(
        db,
        str(user.id),
        auth.create_refresh_token({"sub": str(user.id)}),
        expires_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    foreign = auth.create_session(db, str(other.id), auth.create_refresh_token({"sub": str(other.id)}))

    as_user(client, user)
    listed = client.get("/v2/auth/sessions")
    assert listed.status_code == 200
    ids = [item["id"] for item in listed.json()]
    assert str(active.id) in ids
    assert str(expired.id) not in ids
    assert "device_name" in listed.json()[0]

    assert client.delete(f"/v2/auth/sessions/{foreign.id}").status_code == 404
    assert client.delete(f"/v2/auth/sessions/{uuid.uuid4()}").status_code == 404
    assert client.delete("/v2/auth/sessions/no-uuid").status_code == 404

    revoked = client.delete(f"/v2/auth/sessions/{active.id}")
    assert revoked.status_code == 200
    db.refresh(active)
    assert active.is_active is False


# --- /v2/auth/forgot-password y /v2/auth/reset-password ---


def test_forgot_and_reset_password(client, db, monkeypatch):
    pw = _pw()
    new_pw = _pw()
    user = make_user(db, password=pw)
    user.must_change_password = True
    db.commit()

    sent: list[tuple[str, str]] = []

    async def _fake_send(email: str, token: str):
        sent.append((email, token))

    monkeypatch.setattr(email_utils, "send_password_reset_email", _fake_send)

    missing_resp = client.post("/v2/auth/forgot-password", json={"email": "nobody@vesotel.com"})
    ok_resp = client.post("/v2/auth/forgot-password", json={"email": user.email})
    assert missing_resp.status_code == 200
    assert ok_resp.status_code == 200
    assert missing_resp.json() == ok_resp.json()
    assert len(sent) == 1

    reset_token = sent[0][1]
    reset_resp = client.post("/v2/auth/reset-password", json={"token": reset_token, "new_password": new_pw})
    assert reset_resp.status_code == 200, reset_resp.text
    db.refresh(user)
    assert user.must_change_password is False
    assert auth.verify_password(new_pw, user.hashed_password)

    # Reuso del token consumido falla con 400
    assert client.post("/v2/auth/reset-password", json={"token": reset_token, "new_password": _pw()}).status_code == 400


def test_forgot_password_mail_failure_keeps_uniform_response(client, db, monkeypatch):
    # Issue #224 punto 1: un fallo de envio no revela si el correo existe ni responde 500.
    user = make_user(db)

    async def _failing_send(email: str, token: str):
        raise RuntimeError("smtp caido")

    monkeypatch.setattr(email_utils, "send_password_reset_email", _failing_send)

    missing_resp = client.post("/v2/auth/forgot-password", json={"email": "nobody@vesotel.com"})
    existing_resp = client.post("/v2/auth/forgot-password", json={"email": user.email})
    assert missing_resp.status_code == 200
    assert existing_resp.status_code == 200
    assert existing_resp.json() == missing_resp.json()


def test_forgot_password_schedules_email_in_background(client, db, monkeypatch):
    # Issue #240 (R-ACC-89): el envio se encola como background task; la peticion no envia en linea.
    from fastapi import BackgroundTasks

    user = make_user(db)

    scheduled: list[tuple[str, tuple]] = []

    def _spy_add_task(self, func, *args, **kwargs):
        scheduled.append((func.__name__, args))

    sent: list[str] = []

    async def _fake_send(email: str, token: str):
        sent.append(email)

    monkeypatch.setattr(BackgroundTasks, "add_task", _spy_add_task)
    monkeypatch.setattr(email_utils, "send_password_reset_email", _fake_send)

    missing_resp = client.post("/v2/auth/forgot-password", json={"email": "nobody@vesotel.com"})
    existing_resp = client.post("/v2/auth/forgot-password", json={"email": user.email})
    assert missing_resp.status_code == 200
    assert existing_resp.status_code == 200
    assert existing_resp.json() == missing_resp.json()
    assert sent == []

    # Solo el correo existente encola tarea; el inexistente no encola nada.
    assert [name for name, _ in scheduled] == ["send_password_reset_email"]
    (pending,) = scheduled[0][1]
    assert pending.email == user.email
    assert pending.user_id == str(user.id)


def test_reset_password_valid_token_for_deleted_user_returns_400(client, db):
    # Issue #240 (R-ACC-88): token valido de un usuario borrado responde 400, igual que un token invalido (no 404).
    user = make_user(db)
    token = auth.create_reset_token(user.email)
    db.delete(user)
    db.commit()

    invalid_resp = client.post("/v2/auth/reset-password", json={"token": "no-valido", "new_password": _pw()})
    deleted_resp = client.post("/v2/auth/reset-password", json={"token": token, "new_password": _pw()})
    assert invalid_resp.status_code == 400
    assert deleted_resp.status_code == 400
    assert deleted_resp.json() == invalid_resp.json()


def test_logout_deletes_auth_cookies_with_secure_httponly_samesite(client, db):
    # Issue #224 punto 4: las cookies de borrado llevan los mismos flags que las de set_cookie.
    pw = _pw()
    user = make_user(db, password=pw)
    login = client.post("/v2/auth/token", data={"username": user.email, "password": pw})
    assert login.status_code == 200, login.text

    logged_out = client.post("/v2/auth/logout")
    assert logged_out.status_code == 200
    for name in ("access_token", "refresh_token", "admin_access_token", "admin_refresh_token"):
        assert _has_cookie_attrs(logged_out, name), f"cookie {name} sin Secure/HttpOnly/SameSite=lax"


def test_reset_password_revokes_all_active_sessions(client, db, monkeypatch):
    # R-ACC-82 (ampliado por issue #224 punto 5): restablecer por correo revoca todas las sesiones activas.
    pw = _pw()
    user = make_user(db, password=pw)

    sent: list[tuple[str, str]] = []

    async def _fake_send(email: str, token: str):
        sent.append((email, token))

    monkeypatch.setattr(email_utils, "send_password_reset_email", _fake_send)

    first = client.post("/v2/auth/token", data={"username": user.email, "password": pw})
    assert first.status_code == 200, first.text
    old_refresh = _cookie_header(first, "refresh_token")
    client.cookies.clear()
    second = client.post("/v2/auth/token", data={"username": user.email, "password": pw})
    assert second.status_code == 200, second.text
    client.cookies.clear()

    assert client.post("/v2/auth/forgot-password", json={"email": user.email}).status_code == 200
    reset_token = sent[0][1]
    reset_resp = client.post("/v2/auth/reset-password", json={"token": reset_token, "new_password": _pw()})
    assert reset_resp.status_code == 200, reset_resp.text

    db.expire_all()
    sessions = db.query(models.UserSession).filter(models.UserSession.user_id == user.id).all()
    assert len(sessions) >= 2
    assert all(s.is_active is False and s.revoked_at is not None for s in sessions)

    client.cookies.set("refresh_token", old_refresh)
    assert client.post("/v2/auth/refresh-token").status_code == 401


# --- /v2/auth/switch-scope, /v2/admin/impersonate y /v2/auth/stop-impersonation (#199) ---


def test_impersonate_switch_scope_and_stop_impersonation_flow(client, db):
    """R-ACC-42, R-ACC-52, R-ACC-66, R-ACC-67, R-AUD-23, R-AUD-24: flujo completo de suplantacion v2."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    company_a = make_company(db, name="Escuela A")
    company_b = make_company(db, name="Escuela B")
    make_member(db, target, company_a, role="worker")
    make_member(db, target, company_b, role="manager")

    as_user(client, pa)
    pa_access = client.cookies.get("access_token")
    pa_refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full"})
    client.cookies.set("refresh_token", pa_refresh)

    imp = client.post(f"/v2/admin/impersonate/{target.id}")
    assert imp.status_code == 200, imp.text
    assert imp.json() == {"access_token": "cookie", "token_type": "bearer", "requires_2fa": False}
    assert _cookie_header(imp, "admin_access_token") == pa_access
    assert _cookie_header(imp, "admin_refresh_token") == pa_refresh
    imp_access = _cookie_header(imp, "access_token")
    imp_refresh = _cookie_header(imp, "refresh_token")
    assert imp_access and imp_refresh

    # Bloqueo de escrituras en suplantacion (R-ACC-66)
    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    client.cookies.set("refresh_token", imp_refresh)
    client.cookies.set("admin_access_token", pa_access)
    client.cookies.set("admin_refresh_token", pa_refresh)
    write_resp = client.post("/v2/companies", json={"name": "Prohibida"})
    assert write_resp.status_code == 403

    # Cambio de empresa durante suplantacion en snake_case
    switched = client.post("/v2/auth/switch-scope", json={"company_id": str(company_b.id)})
    assert switched.status_code == 200, switched.text
    switched_access = _cookie_header(switched, "access_token")
    switched_payload = auth.jwt.decode(switched_access, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
    assert switched_payload["cid"] == str(company_b.id)
    assert switched_payload["scope"] == "impersonated"

    # Salida de suplantacion restaura cookies del PA y audita inicio/fin (R-ACC-67)
    client.cookies.set("access_token", switched_access)
    stop = client.post("/v2/auth/stop-impersonation")
    assert stop.status_code == 200, stop.text
    assert stop.json() == {"message": "Returned to admin session"}
    assert _cookie_header(stop, "access_token") == pa_access
    assert _cookie_header(stop, "refresh_token") == pa_refresh
    set_cookies = " ".join(stop.headers.get_list("set-cookie"))
    assert 'admin_access_token=""' in set_cookies
    assert 'admin_refresh_token=""' in set_cookies
    actions = [row.action for row in db.query(models.AuditLog).all()]
    assert "impersonation.started" in actions
    assert "impersonation.ended" in actions


def test_stop_impersonation_without_token_responds_401(client):
    """R-ACC-15, #227: sin token de acceso, stop-impersonation responde 401 (antes respondia 200)."""
    client.cookies.clear()
    resp = client.post("/v2/auth/stop-impersonation")
    assert resp.status_code == 401, resp.text


def test_switch_scope_multicompany_isolation(client, db):
    """R-ACC-37, R-ACC-39, R-ACC-61: aislamiento multiempresa en switch-scope y contexto neutro del PA."""
    user = make_user(db)
    home = make_company(db, name="Propia")
    other = make_company(db, name="Ajena")
    suspended = make_company(db, name="Suspendida", is_active=False)
    make_member(db, user, home, role="worker")
    make_member(db, user, suspended, role="worker")
    as_user(client, user, home)

    assert client.post("/v2/auth/switch-scope", json={"company_id": str(other.id)}).status_code == 403
    assert client.post("/v2/auth/switch-scope", json={"company_id": str(uuid.uuid4())}).status_code == 403
    assert client.post("/v2/auth/switch-scope", json={"company_id": str(suspended.id)}).status_code == 403

    pa = make_user(db, role="admin")
    as_user(client, pa)
    neutral = client.post("/v2/auth/switch-scope", json={})
    assert neutral.status_code == 200
    neutral_payload = auth.jwt.decode(_cookie_header(neutral, "access_token"), auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
    assert "cid" not in neutral_payload


# --- ADR-0006: sin imports de models/crud/sqlalchemy/routers.auth en routers v2 ---


@pytest.mark.parametrize(
    "rel_path",
    [
        "routers/v2/auth.py",
        "routers/v2/auth_schemas.py",
        "routers/v2/admin/users.py",
        "routers/v2/admin/audit_logs.py",
        "routers/v2/audit_schemas.py",
    ],
)
def test_v2_auth_router_has_no_forbidden_imports(rel_path):
    source = (BACKEND_DIR / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden = {"models", "crud", "sqlalchemy", "schemas"}
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in forbidden or alias.name in {"routers.auth", "routers.users"}:
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in forbidden or node.module in {"routers.auth", "routers.users"}:
                found.append(node.module)
            if node.module == "routers" and any(a.name in {"auth", "users"} for a in node.names):
                found.append(f"routers.{{{','.join(a.name for a in node.names)}}}")
    assert not found, f"Imports prohibidos por ADR-0006 en {rel_path}: {found}"


# --- Gateway: rutas v2 en auth_limit_key y refresh_limit_key ---


@pytest.mark.parametrize("conf_name", ["gateway/nginx.conf", "gateway/nginx.dev.conf"])
def test_gateway_rate_limit_maps_cover_v2_auth_routes(conf_name):
    text = (REPO_DIR / conf_name).read_text(encoding="utf-8")

    auth_block = re.search(r"map \$uri \$auth_limit_key \{(.*?)\}", text, re.DOTALL)
    refresh_block = re.search(r"map \$uri \$refresh_limit_key \{(.*?)\}", text, re.DOTALL)
    assert auth_block and refresh_block

    auth_patterns = re.findall(r"~(\^[^\s]+)", auth_block.group(1))
    refresh_patterns = re.findall(r"~(\^[^\s]+)", refresh_block.group(1))

    assert "^/api/admin/impersonate/" not in auth_patterns
    for uri in (
        "/api/v2/auth/token",
        "/api/v2/auth/verify-2fa",
        "/api/v2/auth/dev-login",
        "/api/v2/auth/forgot-password",
        "/api/v2/auth/reset-password",
        "/api/v2/auth/2fa/setup",
        "/api/v2/auth/2fa/activate",
        "/api/v2/auth/2fa/disable",
        "/api/v2/me/password-setup-email",
        "/api/v2/admin/impersonate/00000000-0000-0000-0000-000000000001",
    ):
        assert any(re.search(pat, uri) for pat in auth_patterns), f"{uri} sin limite en {conf_name}"

    assert any(re.search(pat, "/api/v2/auth/refresh-token") for pat in refresh_patterns)
    assert "zone=auth_zone:10m rate=10r/m;" in text
    assert "zone=refresh_zone:10m rate=60r/m;" in text


@pytest.mark.parametrize("conf_name", ["gateway/nginx.conf", "gateway/nginx.dev.conf"])
def test_gateway_rate_limit_maps_cover_google_routes(conf_name):
    """R-ACC-94: google/start y google/callback entran en auth_limit_key (auth_zone, 10 r/m por IP)."""
    text = (REPO_DIR / conf_name).read_text(encoding="utf-8")

    auth_block = re.search(r"map \$uri \$auth_limit_key \{(.*?)\}", text, re.DOTALL)
    assert auth_block, f"falta map $uri $auth_limit_key en {conf_name}"
    auth_patterns = re.findall(r"~(\^[^\s]+)", auth_block.group(1))

    other_patterns = []
    for name in ("refresh_limit_key", "register_limit_key"):
        block = re.search(rf"map \$uri \${name} \{{(.*?)\}}", text, re.DOTALL)
        if block:
            other_patterns += re.findall(r"~(\^[^\s]+)", block.group(1))

    google_uris = (
        "/api/v2/auth/google/start",
        "/api/v2/auth/google/start/",
        "/api/v2/auth/google/callback",
        "/api/v2/auth/google/callback/",
    )
    for uri in google_uris:
        assert any(re.search(pat, uri) for pat in auth_patterns), f"{uri} sin limite en {conf_name}"
        assert not any(re.search(pat, uri) for pat in other_patterns), (
            f"{uri} casa con refresh/register_limit_key en {conf_name}"
        )

    assert "limit_req zone=auth_zone burst=5 nodelay;" in text
