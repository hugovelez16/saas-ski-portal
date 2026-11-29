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


# --- ADR-0006: sin imports de models/crud/sqlalchemy en routers/v2/auth* ---


@pytest.mark.parametrize("rel_path", ["routers/v2/auth.py", "routers/v2/auth_schemas.py"])
def test_v2_auth_router_has_no_forbidden_imports(rel_path):
    source = (BACKEND_DIR / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden = {"models", "crud", "sqlalchemy"}
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in forbidden:
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in forbidden:
                found.append(node.module)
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

    for uri in (
        "/api/v2/auth/token",
        "/api/v2/auth/verify-2fa",
        "/api/v2/auth/dev-login",
        "/api/v2/auth/forgot-password",
        "/api/v2/auth/reset-password",
        "/api/v2/auth/2fa/setup",
        "/api/v2/auth/2fa/activate",
        "/api/v2/auth/2fa/disable",
    ):
        assert any(re.search(pat, uri) for pat in auth_patterns), f"{uri} sin limite en {conf_name}"

    assert any(re.search(pat, "/api/v2/auth/refresh-token") for pat in refresh_patterns)
    assert "zone=auth_zone:10m rate=10r/m;" in text
    assert "zone=refresh_zone:10m rate=60r/m;" in text
