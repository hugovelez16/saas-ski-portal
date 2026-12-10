"""Pruebas HTTP de alta publica, verificacion de correo, reenvio y rate limit de gateway (#200)."""

import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import auth
import contracts
import database
import email_utils
import main
import models
import pytest
from fastapi.testclient import TestClient
from src.access.infrastructure.email_verification_repository import SqlAlchemyEmailVerificationRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository

from tests.factories import make_company, make_user

REPO_DIR = Path(__file__).resolve().parents[4]


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _patch_verification_mailer(monkeypatch, *, fail: bool = False) -> list[dict]:
    sent: list[dict] = []

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        if fail:
            raise RuntimeError(f"smtp down for {email} token={token}")
        sent.append({"email": email, "first_name": first_name, "token": token})

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)
    return sent


def test_public_register_creates_user_autonomous_company_worker_and_audits(client, db, monkeypatch):
    """R-ACC-11, R-ACC-75, R-ACC-76, R-ACC-77, R-ACC-84, R-AUD-29, R-EMP-40: alta publica completa."""
    sent = _patch_verification_mailer(monkeypatch)
    password = _pw()
    email = f"nuevo_{secrets.token_hex(4)}@vesotel.com"

    resp = client.post(
        "/v2/auth/register",
        json={
            "email": email.upper(),
            "password": password,
            "first_name": "Laura",
            "last_name": "Gomez",
        },
    )

    assert resp.status_code == 202, resp.text
    assert "message" in resp.json()
    assert len(sent) == 1
    assert sent[0]["email"] == email

    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.role == models.UserRole.user
    assert user.is_active is True
    assert user.email_verified_at is None
    assert user.must_change_password is False

    memberships = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).all()
    assert len(memberships) == 1
    member = memberships[0]
    assert member.role == models.CompanyRole.worker
    assert member.is_active is True
    assert member.is_gross is False
    # R-ACC-77: sin membresia manager ni admin
    assert all(m.role == models.CompanyRole.worker for m in memberships)

    company = db.query(models.Company).filter(models.Company.id == member.company_id).one()
    assert company.name == "Empresa de Laura Gomez"
    assert company.is_managed is False
    assert company.is_active is True
    assert company.tax_config == {}
    assert company.settings == {}
    assert set(company.worklog_definitions.keys()) == {"por_horas", "por_dias", "fijo"}
    validated = contracts.WorklogDefinitions.model_validate(company.worklog_definitions)
    assert validated.root["por_horas"].unit == "hours"
    assert validated.root["por_dias"].unit == "days"
    assert validated.root["fijo"].unit == "fixed"
    for item in validated.root.values():
        assert item.is_active is True
        assert item.options == []

    tokens = db.query(models.EmailVerificationToken).filter(models.EmailVerificationToken.user_id == user.id).all()
    assert len(tokens) == 1
    assert tokens[0].used_at is None
    assert len(tokens[0].token_hash) == 64
    assert tokens[0].token_hash != sent[0]["token"]

    audit_row = (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == "user.registered", models.AuditLog.target_user_id == user.id)
        .one()
    )
    assert password not in str(audit_row.new_value) + str(audit_row.extra_data)
    assert sent[0]["token"] not in str(audit_row.new_value) + str(audit_row.extra_data)


def test_public_register_existing_email_returns_same_202_and_does_not_overwrite(client, db, monkeypatch):
    """R-ACC-84: correo ya registrado devuelve el mismo 202 y no pisa la cuenta existente."""
    sent = _patch_verification_mailer(monkeypatch)
    existing = make_user(db, email=f"pa_created_{secrets.token_hex(4)}@vesotel.com")
    original_hash = existing.hashed_password
    original_first_name = existing.first_name

    resp = client.post(
        "/v2/auth/register",
        json={
            "email": existing.email,
            "password": _pw(),
            "first_name": "Otro",
            "last_name": "Nombre",
        },
    )
    new_email = f"nuevo_{secrets.token_hex(4)}@vesotel.com"
    resp_new = client.post(
        "/v2/auth/register",
        json={
            "email": new_email,
            "password": _pw(),
            "first_name": "Nuevo",
            "last_name": "Usuario",
        },
    )

    assert resp.status_code == 202
    assert resp_new.status_code == 202
    assert resp.json() == resp_new.json()
    db.refresh(existing)
    assert existing.hashed_password == original_hash
    assert existing.first_name == original_first_name
    assert db.query(models.CompanyMember).filter(models.CompanyMember.user_id == existing.id).count() == 0
    assert len(sent) == 1 and sent[0]["email"] == new_email


def test_public_register_returns_202_and_logs_user_id_only_when_email_delivery_fails(client, db, monkeypatch, caplog):
    """R-ACC-84: si falla el envio tras commit, devuelve 202, conserva el alta y solo loguea user_id."""
    _patch_verification_mailer(monkeypatch, fail=True)
    email = f"mailfail_{secrets.token_hex(4)}@vesotel.com"

    with caplog.at_level(logging.ERROR):
        resp = client.post(
            "/v2/auth/register",
            json={
                "email": email,
                "password": _pw(),
                "first_name": "Carlos",
                "last_name": "Ruiz",
            },
        )

    assert resp.status_code == 202
    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.email_verified_at is None
    assert db.query(models.Company).filter(models.Company.name == "Empresa de Carlos Ruiz").count() == 1
    assert db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).count() == 1
    assert db.query(models.EmailVerificationToken).filter(models.EmailVerificationToken.user_id == user.id).count() == 1
    assert str(user.id) in caplog.text
    assert email not in caplog.text


def test_public_register_sends_verification_email_after_commit(client, db, monkeypatch):
    """R-ACC-84: el envio de correo ocurre despues de confirmar la transaccion en BD."""
    events: list[str] = []
    original_commit = SqlAlchemyEmailVerificationRepository.commit

    async def _tracked_commit(self):
        await original_commit(self)
        events.append("commit")

    async def _tracked_send(email: str, *, first_name: str = "", token: str):
        events.append("send_email")

    monkeypatch.setattr(SqlAlchemyEmailVerificationRepository, "commit", _tracked_commit)
    monkeypatch.setattr(email_utils, "send_email_verification_email", _tracked_send)

    resp = client.post(
        "/v2/auth/register",
        json={
            "email": f"order_{secrets.token_hex(4)}@vesotel.com",
            "password": _pw(),
            "first_name": "Orden",
            "last_name": "Test",
        },
    )

    assert resp.status_code == 202
    assert events == ["commit", "send_email"]


def test_public_register_is_atomic_when_company_creation_fails(db, monkeypatch):
    """R-ACC-84: si falla la creacion de la empresa no queda usuario, membresia, token ni auditoria."""
    email = f"atomic_db_{secrets.token_hex(4)}@vesotel.com"

    async def _fail_save(self, company, *, commit: bool = True):
        raise RuntimeError("forced company save failure")

    monkeypatch.setattr(SqlAlchemyCompanyRepository, "save", _fail_save)

    def _override_get_db():
        yield db

    main.app.dependency_overrides[database.get_db] = _override_get_db
    try:
        local_client = TestClient(main.app, raise_server_exceptions=False)
        resp = local_client.post(
            "/v2/auth/register",
            json={
                "email": email,
                "password": _pw(),
                "first_name": "Atomic",
                "last_name": "Failure",
            },
        )
    finally:
        main.app.dependency_overrides.clear()

    assert resp.status_code == 500
    assert db.query(models.User).filter(models.User.email == email).count() == 0
    assert db.query(models.Company).filter(models.Company.name == "Empresa de Atomic Failure").count() == 0
    assert db.query(models.CompanyMember).count() == 0
    assert db.query(models.EmailVerificationToken).count() == 0
    assert db.query(models.AuditLog).filter(models.AuditLog.action == "user.registered").count() == 0


def test_login_blocks_unverified_user_with_403_until_verified(client, db, monkeypatch):
    """R-ACC-83, R-ACC-85, R-AUD-30: usuario sin verificar da 403 hasta confirmar su correo."""
    sent = _patch_verification_mailer(monkeypatch)
    password = _pw()
    email = f"login_{secrets.token_hex(4)}@vesotel.com"

    reg = client.post(
        "/v2/auth/register",
        json={"email": email, "password": password, "first_name": "Mario", "last_name": "Sanz"},
    )
    assert reg.status_code == 202

    blocked = client.post("/v2/auth/token", data={"username": email, "password": password})
    assert blocked.status_code == 403, blocked.text
    assert "verificar" in blocked.json()["detail"].lower()
    assert "desactivada" not in blocked.json()["detail"].lower()
    assert not blocked.headers.get_list("set-cookie")

    raw_token = sent[0]["token"]
    verify = client.post("/v2/auth/verify-email", json={"token": raw_token})
    assert verify.status_code == 200, verify.text

    user = db.query(models.User).filter(models.User.email == email).one()
    assert user.email_verified_at is not None
    assert (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == "user.email_verified", models.AuditLog.target_user_id == user.id)
        .count()
        == 1
    )

    ok = client.post("/v2/auth/token", data={"username": email, "password": password})
    assert ok.status_code == 200, ok.text
    assert ok.json()["requires_2fa"] is False


def test_verify_email_rejects_reused_expired_and_nonexistent_with_same_error(client, db, monkeypatch):
    """R-ACC-85: token usado, caducado (24 h) e inexistente devuelven el mismo error generico."""
    sent = _patch_verification_mailer(monkeypatch)
    email = f"tok_{secrets.token_hex(4)}@vesotel.com"
    client.post(
        "/v2/auth/register",
        json={"email": email, "password": _pw(), "first_name": "Elena", "last_name": "Diaz"},
    )
    raw_token = sent[0]["token"]
    assert client.post("/v2/auth/verify-email", json={"token": raw_token}).status_code == 200

    reused = client.post("/v2/auth/verify-email", json={"token": raw_token})

    expired_raw = secrets.token_urlsafe(32)
    user = db.query(models.User).filter(models.User.email == email).one()
    db.add(
        models.EmailVerificationToken(
            user_id=user.id,
            token_hash=auth.hash_refresh_token(expired_raw),
            expires_at=datetime.now(UTC) - timedelta(hours=1),
        )
    )
    db.commit()
    expired = client.post("/v2/auth/verify-email", json={"token": expired_raw})
    missing = client.post("/v2/auth/verify-email", json={"token": secrets.token_urlsafe(32)})

    assert reused.status_code == 400
    assert expired.status_code == 400
    assert missing.status_code == 400
    assert reused.json() == expired.json() == missing.json()


def test_resend_verification_invalidates_previous_and_returns_uniform_202(client, db, monkeypatch):
    """R-ACC-86: resend-verification invalida el token previo y responde 202 uniforme."""
    sent = _patch_verification_mailer(monkeypatch)
    email = f"resend_{secrets.token_hex(4)}@vesotel.com"
    client.post(
        "/v2/auth/register",
        json={"email": email, "password": _pw(), "first_name": "Hugo", "last_name": "Sol"},
    )
    first_token = sent[0]["token"]

    r_pending = client.post("/v2/auth/resend-verification", json={"email": email})
    r_missing = client.post("/v2/auth/resend-verification", json={"email": f"none_{secrets.token_hex(4)}@vesotel.com"})

    assert r_pending.status_code == 202
    assert r_missing.status_code == 202
    assert r_pending.json() == r_missing.json()
    assert len(sent) == 2

    second_token = sent[1]["token"]
    assert second_token != first_token
    assert client.post("/v2/auth/verify-email", json={"token": first_token}).status_code == 400
    assert client.post("/v2/auth/verify-email", json={"token": second_token}).status_code == 200

    r_verified = client.post("/v2/auth/resend-verification", json={"email": email})
    assert r_verified.status_code == 202
    assert r_verified.json() == r_pending.json()
    assert len(sent) == 2


def test_resend_verification_returns_202_and_logs_user_id_only_on_mail_error(client, db, monkeypatch, caplog):
    """R-ACC-86: fallo de correo en resend-verification devuelve 202 y solo loguea user_id."""
    _patch_verification_mailer(monkeypatch)
    email = f"resend_fail_{secrets.token_hex(4)}@vesotel.com"
    client.post(
        "/v2/auth/register",
        json={"email": email, "password": _pw(), "first_name": "Iris", "last_name": "Vega"},
    )
    user = db.query(models.User).filter(models.User.email == email).one()

    _patch_verification_mailer(monkeypatch, fail=True)
    with caplog.at_level(logging.ERROR):
        resp = client.post("/v2/auth/resend-verification", json={"email": email})

    assert resp.status_code == 202
    assert str(user.id) in caplog.text
    assert email not in caplog.text


def test_register_with_pending_invitation_still_creates_own_company_and_accepts_later(client, db, monkeypatch):
    """R-ACC-84, R-MEM-23: invitacion pendiente crea empresa propia y se acepta tras verificar email."""
    sent = _patch_verification_mailer(monkeypatch)
    school = make_company(db, name="Escuela Sierra", is_managed=True)
    inviter = make_user(db)
    invited_email = f"inv_{secrets.token_hex(4)}@vesotel.com"
    invite_raw = secrets.token_urlsafe(32)
    db.add(
        models.CompanyInvitation(
            company_id=school.id,
            email=invited_email,
            token_hash=auth.hash_refresh_token(invite_raw),
            invited_by_user_id=inviter.id,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
    )
    db.commit()

    password = _pw()
    reg = client.post(
        "/v2/auth/register",
        json={"email": invited_email, "password": password, "first_name": "Nora", "last_name": "Paz"},
    )
    assert reg.status_code == 202

    user = db.query(models.User).filter(models.User.email == invited_email).one()
    memberships = db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).all()
    assert len(memberships) == 1
    assert memberships[0].company_id != school.id

    assert client.post("/v2/auth/verify-email", json={"token": sent[0]["token"]}).status_code == 200
    login = client.post("/v2/auth/token", data={"username": invited_email, "password": password})
    assert login.status_code == 200
    access_cookie = next(
        raw.partition("=")[2].split(";", 1)[0]
        for raw in login.headers.get_list("set-cookie")
        if raw.startswith("access_token=")
    )
    client.cookies.set("access_token", access_cookie)

    accepted = client.post("/v2/invitations/accept", json={"token": invite_raw})
    assert accepted.status_code == 200, accepted.text
    company_ids = {
        m.company_id for m in db.query(models.CompanyMember).filter(models.CompanyMember.user_id == user.id).all()
    }
    assert school.id in company_ids
    assert len(company_ids) == 2


@pytest.mark.parametrize("conf_name", ["gateway/nginx.conf", "gateway/nginx.dev.conf"])
def test_gateway_rate_limit_maps_cover_public_register_routes(conf_name):
    """R-ACC-93: verify-email sigue en auth_limit_key (auth_zone); register y resend-verification salen a register_limit_key."""
    text = (REPO_DIR / conf_name).read_text(encoding="utf-8")
    auth_block = re.search(r"map \$uri \$auth_limit_key \{(.*?)\}", text, re.DOTALL)
    assert auth_block
    auth_patterns = re.findall(r"~(\^[^\s]+)", auth_block.group(1))

    verify_uri = "/api/v2/auth/verify-email"
    assert any(re.search(pat, verify_uri) for pat in auth_patterns), f"{verify_uri} sin limite en {conf_name}"

    register_block = re.search(r"map \$uri \$register_limit_key \{(.*?)\}", text, re.DOTALL)
    assert register_block, f"falta map register_limit_key en {conf_name}"
    register_patterns = re.findall(r"~(\^[^\s]+)", register_block.group(1))
    for uri in (
        "/api/v2/auth/register",
        "/api/v2/auth/register/",
        "/api/v2/auth/resend-verification",
        "/api/v2/auth/resend-verification/",
    ):
        assert any(re.search(pat, uri) for pat in register_patterns), f"{uri} sin register_limit_key en {conf_name}"
        assert not any(re.search(pat, uri) for pat in auth_patterns), f"{uri} sigue en auth_limit_key en {conf_name}"

    assert "limit_req_zone $register_limit_key zone=register_zone:10m rate=5r/m;" in text
    assert "limit_req zone=register_zone burst=4 nodelay;" in text
    assert "zone=auth_zone:10m rate=10r/m;" in text
