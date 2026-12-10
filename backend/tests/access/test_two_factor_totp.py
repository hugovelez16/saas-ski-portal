"""
Pruebas del 2FA TOTP: verificacion protegida (limite de intentos y anti-replay),
cifrado del secreto y endpoints /v2/auth/verify-2fa, /v2/auth/2fa/setup, /v2/auth/2fa/activate y /v2/auth/2fa/disable.

Redis se sustituye por un doble en memoria. Los tests de endpoints llaman por HTTP y usan la BD de test.
"""

import uuid
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import auth
import models
import pyotp
import pytest
from fastapi import HTTPException

from tests.factories import as_user
from tests.factories import make_user as make_db_user


class FakeRedis:
    """Doble en memoria con la parte de la API de redis-py que usa auth.py."""

    def __init__(self):
        self.store = {}
        self.ttl = {}

    def get(self, key):
        return self.store.get(key)

    def incr(self, key):
        self.store[key] = int(self.store.get(key, 0)) + 1
        return self.store[key]

    def expire(self, key, seconds):
        self.ttl[key] = seconds

    def set(self, key, value, ex=None, nx=False):
        if nx and key in self.store:
            return None
        self.store[key] = value
        if ex is not None:
            self.ttl[key] = ex
        return True

    def delete(self, key):
        return 1 if self.store.pop(key, None) is not None else 0


class FakeRedisManager:
    def __init__(self, client):
        self.client = client

    def get(self, key):
        return self.client.get(key)

    def set(self, key, value, ex=3600):
        return bool(self.client.set(key, value, ex=ex))

    def delete(self, key):
        return self.client.delete(key) > 0


@pytest.fixture
def fake_redis(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(auth, "redis_manager", FakeRedisManager(client))
    return client


def make_user(secret=None, enabled=True):
    secret = secret or pyotp.random_base32()
    return SimpleNamespace(
        id=uuid.uuid4(),
        email="usuario@vesotel.com",
        is_2fa_enabled=enabled,
        otp_secret=auth.encrypt_secret(secret),
        token_scope="2fa_pending",
    ), secret


def make_request(token=None):
    request = MagicMock()
    request.cookies = {"access_token": token} if token else {}
    request.headers = {}
    request.client.host = "127.0.0.1"
    return request


# --- Cifrado del secreto ---


def test_secret_is_stored_encrypted_and_round_trips():
    secret = pyotp.random_base32()
    encrypted = auth.encrypt_secret(secret)
    assert encrypted != secret
    assert secret not in encrypted
    assert auth.decrypt_secret(encrypted) == secret


def test_provisioning_uri_uses_issuer_from_environment(monkeypatch):
    monkeypatch.setenv("TOTP_ISSUER_NAME", "Escuela Test")
    uri = auth.get_totp_uri(pyotp.random_base32(), "usuario@vesotel.com")
    assert uri.startswith("otpauth://totp/")
    assert "Escuela%20Test" in uri


# --- Verificacion protegida ---


def test_valid_code_is_accepted(fake_redis):
    user, secret = make_user()
    assert auth.verify_totp_with_protection(user, pyotp.TOTP(secret).now()) is True


def test_invalid_code_is_rejected_and_counted(fake_redis):
    user, _ = make_user()
    assert auth.verify_totp_with_protection(user, "000000") is False
    assert fake_redis.store[f"2fa_fail_{user.id}"] == 1
    assert fake_redis.ttl[f"2fa_fail_{user.id}"] == auth.TOTP_FAILURE_WINDOW_SECONDS


def test_replayed_code_is_rejected(fake_redis):
    user, secret = make_user()
    code = pyotp.TOTP(secret).now()
    assert auth.verify_totp_with_protection(user, code) is True
    assert auth.verify_totp_with_protection(user, code) is False


def test_lockout_after_max_failures_returns_429(fake_redis):
    user, secret = make_user()
    for _ in range(auth.TOTP_MAX_FAILURES):
        assert auth.verify_totp_with_protection(user, "000000") is False

    # Incluso un codigo correcto queda bloqueado dentro de la ventana
    with pytest.raises(HTTPException) as exc:
        auth.verify_totp_with_protection(user, pyotp.TOTP(secret).now())
    assert exc.value.status_code == 429


def test_successful_verification_resets_failure_counter(fake_redis):
    user, secret = make_user()
    auth.verify_totp_with_protection(user, "000000")
    auth.verify_totp_with_protection(user, "000000")
    assert auth.verify_totp_with_protection(user, pyotp.TOTP(secret).now()) is True
    assert f"2fa_fail_{user.id}" not in fake_redis.store


def test_redis_unavailable_fails_closed(monkeypatch):
    monkeypatch.setattr(auth, "redis_manager", FakeRedisManager(None))
    user, secret = make_user()
    with pytest.raises(HTTPException) as exc:
        auth.verify_totp_with_protection(user, pyotp.TOTP(secret).now())
    assert exc.value.status_code == 503


def test_redis_error_fails_closed(monkeypatch):
    broken = MagicMock()
    broken.get.side_effect = ConnectionError("redis caido")
    monkeypatch.setattr(auth, "redis_manager", FakeRedisManager(broken))
    user, secret = make_user()
    with pytest.raises(HTTPException) as exc:
        auth.verify_totp_with_protection(user, pyotp.TOTP(secret).now())
    assert exc.value.status_code == 503


# --- /v2/auth/verify-2fa ---


def test_verify_2fa_issues_tokens_and_blacklists_pending_token(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    secret = auth.decrypt_secret(user.otp_secret)
    pending = auth.create_access_token({"sub": str(user.id), "scope": "2fa_pending"}, timedelta(minutes=5))
    jti = auth.jwt.decode(pending, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])["jti"]
    client.cookies.clear()
    client.cookies.set("access_token", pending)

    resp = client.post("/v2/auth/verify-2fa", json={"code": pyotp.TOTP(secret).now()})

    assert resp.status_code == 200, resp.text
    assert resp.json()["requires_2fa"] is False
    assert fake_redis.store[f"bl_{jti}"] == "1"


def test_verify_2fa_rejects_full_scope_token(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    secret = auth.decrypt_secret(user.otp_secret)
    as_user(client, user, scope="full")

    resp = client.post("/v2/auth/verify-2fa", json={"code": pyotp.TOTP(secret).now()})

    assert resp.status_code == 403, resp.text


def test_verify_2fa_rejects_wrong_code(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    as_user(client, user, scope="2fa_pending")

    resp = client.post("/v2/auth/verify-2fa", json={"code": "000000"})

    assert resp.status_code == 400, resp.text


def test_verify_2fa_locks_out_after_repeated_failures(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    secret = auth.decrypt_secret(user.otp_secret)
    as_user(client, user, scope="2fa_pending")
    for _ in range(auth.TOTP_MAX_FAILURES):
        assert client.post("/v2/auth/verify-2fa", json={"code": "000000"}).status_code == 400

    resp = client.post("/v2/auth/verify-2fa", json={"code": pyotp.TOTP(secret).now()})
    assert resp.status_code == 429, resp.text


# --- /v2/auth/2fa/setup, /v2/auth/2fa/activate, /v2/auth/2fa/disable ---


def test_setup_stores_encrypted_secret_and_returns_uri(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=False)
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/setup")

    assert resp.status_code == 200, resp.text
    result = resp.json()
    db.refresh(user)
    assert user.is_2fa_enabled is False
    assert user.otp_secret != result["secret"]
    assert auth.decrypt_secret(user.otp_secret) == result["secret"]
    assert result["qr_code_uri"].startswith("otpauth://totp/")


def test_setup_with_2fa_already_active_returns_409(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    previous_secret = user.otp_secret
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/setup")

    assert resp.status_code == 409, resp.text
    db.refresh(user)
    assert user.otp_secret == previous_secret
    assert user.is_2fa_enabled is True


def test_activate_enables_2fa_with_valid_code(client, db, fake_redis):
    secret = pyotp.random_base32()
    user = make_db_user(db)
    user.is_2fa_enabled = False
    user.otp_secret = auth.encrypt_secret(secret)
    db.commit()
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/activate", json={"code": pyotp.TOTP(secret).now()})

    assert resp.status_code == 200, resp.text
    db.refresh(user)
    assert user.is_2fa_enabled is True
    assert "activated" in resp.json()["message"]


def test_activate_rejects_invalid_code(client, db, fake_redis):
    secret = pyotp.random_base32()
    user = make_db_user(db)
    user.is_2fa_enabled = False
    user.otp_secret = auth.encrypt_secret(secret)
    db.commit()
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/activate", json={"code": "000000"})

    assert resp.status_code == 400, resp.text
    db.refresh(user)
    assert user.is_2fa_enabled is False


def test_activate_without_setup_returns_400(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=False)
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/activate", json={"code": "123456"})

    assert resp.status_code == 400, resp.text


def test_disable_requires_valid_code(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=True)
    secret = auth.decrypt_secret(user.otp_secret)
    as_user(client, user)

    bad = client.post("/v2/auth/2fa/disable", json={"code": "000000"})
    assert bad.status_code == 400, bad.text
    db.refresh(user)
    assert user.is_2fa_enabled is True
    assert user.otp_secret is not None

    ok = client.post("/v2/auth/2fa/disable", json={"code": pyotp.TOTP(secret).now()})
    assert ok.status_code == 200, ok.text
    db.refresh(user)
    assert user.is_2fa_enabled is False
    assert user.otp_secret is None


def test_disable_when_not_enabled_returns_400(client, db, fake_redis):
    user = _db_user_with_2fa(db, enabled=False)
    as_user(client, user)

    resp = client.post("/v2/auth/2fa/disable", json={"code": "123456"})

    assert resp.status_code == 400, resp.text


# --- Reset de 2FA por el administrador de la plataforma ---


def _db_user_with_2fa(db, *, enabled: bool = True):
    """Usuario persistido con 2FA activa (o sin ella) para ejercitar el reset por HTTP."""
    user = make_db_user(db)
    user.is_2fa_enabled = enabled
    user.otp_secret = auth.encrypt_secret(pyotp.random_base32()) if enabled else None
    db.commit()
    db.refresh(user)
    return user


def test_admin_reset_clears_2fa_revokes_sessions_and_audits(client, db, fake_redis):
    admin = make_db_user(db, role="admin")
    user = _db_user_with_2fa(db, enabled=True)
    session = models.UserSession(
        user_id=user.id,
        refresh_token_hash=auth.hash_refresh_token(uuid.uuid4().hex),
        is_active=True,
    )
    db.add(session)
    db.commit()
    fake_redis.store[f"2fa_fail_{user.id}"] = 5

    resp = as_user(client, admin).post(f"/v2/admin/users/{user.id}/reset-2fa")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message": "2FA reset"}
    db.refresh(user)
    assert user.is_2fa_enabled is False
    assert user.otp_secret is None
    db.refresh(session)
    assert session.is_active is False
    assert session.revoked_at is not None
    audit = db.query(models.AuditLog).filter(models.AuditLog.action == "2fa_reset").one()
    assert audit.actor_user_id == admin.id
    assert audit.target_user_id == user.id
    assert audit.extra_data == {"target_email": user.email}
    assert f"2fa_fail_{user.id}" not in fake_redis.store


def test_reset_is_forbidden_for_non_platform_admin(client, db, fake_redis):
    actor = make_db_user(db)  # role user: no es platform admin
    user = _db_user_with_2fa(db, enabled=True)

    resp = as_user(client, actor).post(f"/v2/admin/users/{user.id}/reset-2fa")

    assert resp.status_code == 403, resp.text
    db.refresh(user)
    assert user.is_2fa_enabled is True
    assert user.otp_secret is not None


def test_reset_unknown_user_returns_404(client, db, fake_redis):
    admin = make_db_user(db, role="admin")

    resp = as_user(client, admin).post(f"/v2/admin/users/{uuid.uuid4()}/reset-2fa")

    assert resp.status_code == 404, resp.text


def test_reset_user_without_2fa_returns_400_and_writes_nothing(client, db, fake_redis):
    admin = make_db_user(db, role="admin")
    user = _db_user_with_2fa(db, enabled=False)

    resp = as_user(client, admin).post(f"/v2/admin/users/{user.id}/reset-2fa")

    assert resp.status_code == 400, resp.text
    assert db.query(models.AuditLog).filter(models.AuditLog.target_user_id == user.id).count() == 0
