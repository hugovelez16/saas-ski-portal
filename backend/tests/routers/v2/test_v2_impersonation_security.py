"""Seguridad de la suplantacion en la API v2 (#227): objetivo PA, autosuplantacion y cookies de salida."""

import base64
import json
import secrets
from datetime import UTC, datetime, timedelta

import auth
import models
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt as jose_jwt
from src.access.infrastructure.security.auth_services import RedisTokenBlacklist

from tests.factories import as_user, make_token, make_user


def _cookie_attributes(response, name: str) -> set[str]:
    """Atributos (en minusculas) de la cabecera Set-Cookie que establece o borra `name`."""
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith(f"{name}=")]
    assert headers, f"no hay Set-Cookie para {name}: {response.headers.get_list('set-cookie')}"
    return {part.strip().lower() for part in headers[0].split(";")}


@pytest.mark.parametrize("target_is_self", [False, True], ids=["otro_pa", "si_mismo"])
def test_impersonate_platform_admin_target_responds_403_without_session_or_audit(client, db, target_is_self):
    """R-ACC-50, R-ACC-87: un PA no suplanta a otro PA ni a si mismo; responde 403 y no crea sesion ni auditoria."""
    pa = make_user(db, role="admin")
    target = pa if target_is_self else make_user(db, role="admin")
    as_user(client, pa)

    resp = client.post(f"/v2/admin/impersonate/{target.id}")

    assert resp.status_code == 403, resp.text
    assert db.query(models.UserSession).filter(models.UserSession.user_id == target.id).count() == 0
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "impersonation.started").count() == 0


def test_stop_impersonation_rejects_forged_or_tampered_impersonation_token(client, db):
    """R-ACC-15, #227: un token de suplantacion firmado con otra clave o manipulado no sirve para stop-impersonation."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    claims = {
        "sub": str(target.id),
        "scope": "impersonated",
        "admin_user_id": str(pa.id),
        "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
    }
    foreign_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    foreign_pem = foreign_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    forged = jose_jwt.encode(claims, foreign_pem, algorithm=auth.ALGORITHM)
    valid = auth.create_access_token(data={k: v for k, v in claims.items() if k != "exp"})
    # Se altera el payload (no el ultimo caracter de la firma, cuyos bits bajos de relleno base64url se ignoran).
    header, payload, signature = valid.split(".")
    tampered_claims = {**jose_jwt.get_unverified_claims(valid), "sub": str(pa.id)}
    tampered_payload = base64.urlsafe_b64encode(json.dumps(tampered_claims).encode()).rstrip(b"=").decode()
    assert tampered_payload != payload
    tampered = f"{header}.{tampered_payload}.{signature}"

    for token in (forged, tampered):
        client.cookies.clear()
        client.cookies.set("access_token", token)
        resp = client.post("/v2/auth/stop-impersonation")
        assert resp.status_code == 401, resp.text


def test_stop_impersonation_clears_admin_backup_cookies_with_secure_httponly_samesite(client, db):
    """R-ACC-52, R-ACC-66: al restaurar la sesion del PA, las cookies de respaldo se borran con Secure, HttpOnly y SameSite=lax."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    imp_access = auth.create_access_token(
        data={"sub": str(target.id), "scope": "impersonated", "admin_user_id": str(pa.id)}
    )
    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    client.cookies.set("admin_access_token", make_token(pa))
    client.cookies.set("admin_refresh_token", auth.create_refresh_token({"sub": str(pa.id), "scope": "full"}))

    resp = client.post("/v2/auth/stop-impersonation")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message": "Returned to admin session"}
    for name in ("admin_access_token", "admin_refresh_token"):
        attributes = _cookie_attributes(resp, name)
        assert "secure" in attributes, name
        assert "httponly" in attributes, name
        assert "samesite=lax" in attributes, name


def test_stop_impersonation_without_backup_clears_session_cookies_with_secure_httponly_samesite(client, db):
    """R-ACC-66: sin cookies de respaldo, stop-impersonation borra access_token y refresh_token con Secure, HttpOnly y SameSite=lax."""
    pa = make_user(db, role="admin")
    client.cookies.clear()
    client.cookies.set("access_token", make_token(pa))
    client.cookies.set("refresh_token", auth.create_refresh_token({"sub": str(pa.id), "scope": "full"}))

    resp = client.post("/v2/auth/stop-impersonation")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message": "Impersonation ended (no backup found)"}
    for name in ("access_token", "refresh_token"):
        attributes = _cookie_attributes(resp, name)
        assert "secure" in attributes, name
        assert "httponly" in attributes, name
        assert "samesite=lax" in attributes, name


def _imp_access(pa, target) -> str:
    return auth.create_access_token(data={"sub": str(target.id), "scope": "impersonated", "admin_user_id": str(pa.id)})


def test_repeated_stop_impersonation_with_same_token_audits_once(client, db):
    """R-ACC-67: repetir stop-impersonation con el mismo access de suplantacion responde 200 en ambas llamadas,
    pero solo deja un registro impersonation.ended."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    imp_access = _imp_access(pa, target)

    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    first = client.post("/v2/auth/stop-impersonation")
    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    second = client.post("/v2/auth/stop-impersonation")

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "impersonation.ended").count() == 1


def test_logout_during_impersonation_audits_end_once_and_later_stop_does_not(client, db):
    """R-ACC-67, R-AUD-01: el logout durante una suplantacion audita el fin una sola vez; un stop-impersonation
    posterior con el mismo access no vuelve a auditarlo."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    imp_access = _imp_access(pa, target)

    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    logout = client.post("/v2/auth/logout")

    assert logout.status_code == 200, logout.text
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "impersonation.ended").count() == 1

    client.cookies.clear()
    client.cookies.set("access_token", imp_access)
    stop = client.post("/v2/auth/stop-impersonation")

    assert stop.status_code == 200, stop.text
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "impersonation.ended").count() == 1


def test_stop_impersonation_rejects_token_older_than_refresh_lifetime(client, db):
    """R-ACC-67: un token de suplantacion con firma valida pero iat anterior a la vida del refresh no sirve para
    stop-impersonation (401) y no deja registro impersonation.ended."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    iat = datetime.now(UTC) - timedelta(days=auth.REFRESH_TOKEN_EXPIRE_DAYS + 1)
    claims = {
        "sub": str(target.id),
        "scope": "impersonated",
        "admin_user_id": str(pa.id),
        "type": "access",
        "jti": secrets.token_urlsafe(16),
        "iat": int(iat.timestamp()),
        "exp": int((iat + timedelta(minutes=15)).timestamp()),
    }
    old_token = jose_jwt.encode(claims, auth.PRIVATE_KEY, algorithm=auth.ALGORITHM)

    client.cookies.clear()
    client.cookies.set("access_token", old_token)
    resp = client.post("/v2/auth/stop-impersonation")

    assert resp.status_code == 401, resp.text
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "impersonation.ended").count() == 0


def test_stop_impersonation_does_not_restore_admin_backup_of_another_user(client, db):
    """R-ACC-52: las cookies de respaldo de un admin distinto al del token de suplantacion no se restauran."""
    pa = make_user(db, role="admin")
    other_admin = make_user(db, role="admin")
    target = make_user(db)
    client.cookies.clear()
    client.cookies.set("access_token", _imp_access(pa, target))
    client.cookies.set("admin_access_token", make_token(other_admin))
    client.cookies.set("admin_refresh_token", auth.create_refresh_token({"sub": str(other_admin.id), "scope": "full"}))

    resp = client.post("/v2/auth/stop-impersonation")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message": "Impersonation ended (no backup found)"}


def test_logout_clears_all_session_and_admin_backup_cookies_with_secure_httponly_samesite(client, db):
    """R-ACC-66: logout borra access_token, refresh_token y las cookies de respaldo del PA con Secure, HttpOnly y
    SameSite=lax."""
    pa = make_user(db, role="admin")
    client.cookies.clear()
    client.cookies.set("access_token", make_token(pa))
    client.cookies.set("refresh_token", auth.create_refresh_token({"sub": str(pa.id), "scope": "full"}))
    client.cookies.set("admin_access_token", make_token(pa))
    client.cookies.set("admin_refresh_token", auth.create_refresh_token({"sub": str(pa.id), "scope": "full"}))

    resp = client.post("/v2/auth/logout")

    assert resp.status_code == 200, resp.text
    for name in ("access_token", "refresh_token", "admin_access_token", "admin_refresh_token"):
        attributes = _cookie_attributes(resp, name)
        assert "secure" in attributes, name
        assert "httponly" in attributes, name
        assert "samesite=lax" in attributes, name


def test_logout_during_impersonation_invalidates_admin_backup_token_and_session(client, db):
    """R-ACC-52, R-ACC-67: el logout durante una suplantacion pone en lista negra el access de respaldo del PA y
    revoca la sesion del PA en BD; el refresh de respaldo ya no sirve para refrescar."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    admin_access = make_token(pa)
    admin_refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full"})
    session = auth.create_session(db, str(pa.id), admin_refresh)
    client.cookies.clear()
    client.cookies.set("access_token", _imp_access(pa, target))
    client.cookies.set("admin_access_token", admin_access)
    client.cookies.set("admin_refresh_token", admin_refresh)

    resp = client.post("/v2/auth/logout")

    assert resp.status_code == 200, resp.text
    assert RedisTokenBlacklist().is_blacklisted(admin_access)
    db.refresh(session)
    assert session.is_active is False
    assert session.revoked_at is not None
    client.cookies.clear()
    client.cookies.set("refresh_token", admin_refresh)
    refresh_resp = client.post("/v2/auth/refresh-token")
    assert refresh_resp.status_code == 401, refresh_resp.text
