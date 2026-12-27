"""Pruebas HTTP de usuarios en la API v2: `/v2/me`, `/v2/users/{id}` y `/v2/admin/users...` (#197).

Reglas: R-ACC-04, R-ACC-10, R-ACC-11, R-ACC-16, R-ACC-30, R-ACC-31, R-ACC-32, R-ACC-82 (docs/dominio/acceso.md),
R-ACC-25 (guarda PA), R-ACC-61 (aislamiento por empresa), R-ACC-69 (dominios reservados),
R-MEM-17 (docs/dominio/membresia.md) y R-AUD-01 (docs/dominio/auditoria.md). Cuerpos y respuestas en snake_case (ADR-0008).
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import auth
import email_utils
import models
import pytest
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository

from tests.factories import as_user, make_company, make_member, make_user


def _password() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


@pytest.fixture
def world(db):
    company_a = make_company(db, name="Escuela A")
    company_b = make_company(db, name="Escuela B")
    pa = make_user(db, role="admin")
    manager_a = make_user(db)
    worker_a = make_user(db)
    worker_b = make_user(db)
    make_member(db, manager_a, company_a, role="manager")
    make_member(db, worker_a, company_a, role="worker")
    make_member(db, worker_b, company_b, role="worker")
    return type(
        "World",
        (),
        {
            "pa": pa,
            "company_a": company_a,
            "company_b": company_b,
            "manager_a": manager_a,
            "worker_a": worker_a,
            "worker_b": worker_b,
        },
    )()


@pytest.fixture
def sent_emails(monkeypatch):
    sent: list[tuple[str, str]] = []

    async def _welcome(email, token):
        sent.append(("welcome", email))

    async def _reset(email, token):
        sent.append(("reset", email))

    monkeypatch.setattr(email_utils, "send_welcome_email", _welcome)
    monkeypatch.setattr(email_utils, "send_password_reset_email", _reset)
    return sent


# --- /v2/me ---


def test_get_me_returns_snake_case_profile(client, world):
    """R-ACC-04: perfil propio en snake_case con rol de plataforma, empresa activa y rol activo."""
    as_user(client, world.manager_a, world.company_a)

    resp = client.get("/v2/me")

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert body["id"] == str(world.manager_a.id)
    assert body["is_manager"] is True
    assert body["is_platform_admin"] is False
    assert body["active_company_id"] == str(world.company_a.id)
    assert body["active_role"] == "manager"
    assert body["has_password"] is True
    assert "first_name" in body and "is_read_only_view" in body and "must_change_password" in body
    assert "firstName" not in body and "hashed_password" not in body


def test_get_me_platform_admin_has_no_active_company_or_role(client, world):
    """R-ACC-04: el PA recibe su rol de plataforma sin empresa activa ni rol activo (sin membresias)."""
    as_user(client, world.pa)

    body = client.get("/v2/me").json()

    assert body["is_platform_admin"] is True
    assert body["active_company_id"] is None
    assert body["active_role"] is None


def test_get_me_requires_auth(client, world):
    client.cookies.clear()

    assert client.get("/v2/me").status_code == 401


def test_get_me_inactive_user_gets_401(client, db, world):
    """R-ACC-16: un usuario con users.is_active = false y token aun vigente recibe 401 en /v2/me."""
    as_user(client, world.worker_a, world.company_a)
    assert client.get("/v2/me").status_code == 200
    world.worker_a.is_active = False
    db.commit()

    resp = client.get("/v2/me")

    assert resp.status_code == 401, resp.text


def test_get_me_deleted_user_gets_401(client, db, world):
    """R-ACC-16: si el usuario del token ya no existe, /v2/me responde 401."""
    ghost = make_user(db)
    as_user(client, ghost)
    db.delete(ghost)
    db.commit()

    assert client.get("/v2/me").status_code == 401


def test_get_me_view_as_is_read_only(client, world):
    as_user(client, world.pa, world.company_a, claims={"is_admin": True, "view_as": "manager"})

    resp = client.get("/v2/me")

    assert resp.status_code == 200, resp.text
    assert resp.json()["is_read_only_view"] is True
    assert resp.json()["view_as"] == "manager"


def test_put_me_updates_names_and_discards_none(client, db, world):
    as_user(client, world.worker_a, world.company_a)

    resp = client.put("/v2/me", json={"first_name": "Nuevo", "last_name": None})

    assert resp.status_code == 200, resp.text
    db.refresh(world.worker_a)
    assert world.worker_a.first_name == "Nuevo"
    assert world.worker_a.last_name == "User"


def test_put_me_cannot_escalate_role(client, db, world):
    as_user(client, world.worker_a, world.company_a)

    resp = client.put("/v2/me", json={"first_name": "X", "role": "admin", "is_active": False})

    assert resp.status_code in (200, 422), resp.text
    db.refresh(world.worker_a)
    assert world.worker_a.role == models.UserRole.user and world.worker_a.is_active is True


def test_change_password_ok_and_wrong_current(client, db):
    current, new = _password(), _password()
    user = make_user(db, password=current)
    as_user(client, user)

    wrong = client.post("/v2/me/change-password", json={"current_password": _password(), "new_password": new})
    ok = client.post("/v2/me/change-password", json={"current_password": current, "new_password": new})

    assert wrong.status_code == 400, wrong.text
    assert wrong.json()["detail"] == "Incorrect current password"
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"message": "Password updated successfully"}
    db.refresh(user)
    assert user.must_change_password is False


def test_change_password_revokes_other_sessions_and_keeps_current(client, db):
    """R-ACC-82: cambiar contrasena revoca otras sesiones activas y conserva la sesion actual."""
    current, new = _password(), _password()
    user = make_user(db, password=current)
    other_user = make_user(db)

    current_refresh = auth.create_refresh_token({"sub": str(user.id)})
    other_refresh = auth.create_refresh_token({"sub": str(user.id)})
    revoked_refresh = auth.create_refresh_token({"sub": str(user.id)})
    foreign_refresh = auth.create_refresh_token({"sub": str(other_user.id)})

    current_session = auth.create_session(db, str(user.id), current_refresh)
    other_session = auth.create_session(db, str(user.id), other_refresh)
    already_revoked = auth.create_session(db, str(user.id), revoked_refresh)
    earlier_ts = datetime.now(UTC) - timedelta(hours=2)
    already_revoked.is_active = False
    already_revoked.revoked_at = earlier_ts
    db.commit()
    foreign_session = auth.create_session(db, str(other_user.id), foreign_refresh)

    as_user(client, user)
    client.cookies.set("refresh_token", current_refresh)

    resp = client.post("/v2/me/change-password", json={"current_password": current, "new_password": new})
    assert resp.status_code == 200, resp.text

    db.expire_all()
    refreshed_current = db.get(models.UserSession, current_session.id)
    refreshed_other = db.get(models.UserSession, other_session.id)
    refreshed_already = db.get(models.UserSession, already_revoked.id)
    refreshed_foreign = db.get(models.UserSession, foreign_session.id)

    assert refreshed_current.is_active is True and refreshed_current.revoked_at is None
    assert refreshed_other.is_active is False and refreshed_other.revoked_at is not None
    assert refreshed_already.is_active is False and refreshed_already.revoked_at == earlier_ts
    assert refreshed_foreign.is_active is True and refreshed_foreign.revoked_at is None

    client.cookies.clear()
    client.cookies.set("refresh_token", other_refresh)
    assert client.post("/v2/auth/refresh-token").status_code == 401

    client.cookies.clear()
    client.cookies.set("refresh_token", current_refresh)
    assert client.post("/v2/auth/refresh-token").status_code == 200


def test_get_me_exposes_has_password_false_for_google_user(client, db):
    """#401: /v2/me expone has_password=false para usuarios sin contrasena propia."""
    google_user = make_user(db, has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    as_user(client, google_user)

    resp = client.get("/v2/me")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_password"] is False


def test_change_password_without_current_returns_400_when_has_password(client, db):
    """#401: un usuario con contrasena propia que omite current_password recibe 400."""
    user = make_user(db, password=_password(), has_password=True)
    as_user(client, user)

    empty = client.post("/v2/me/change-password", json={"current_password": "", "new_password": _password()})
    omitted = client.post("/v2/me/change-password", json={"new_password": _password()})

    assert empty.status_code == 400, empty.text
    assert omitted.status_code == 400, omitted.text


def test_change_password_rejects_google_user_without_password(client, db):
    """#401: un usuario con has_password=false no puede fijar clave directa por change-password (400)."""
    user = make_user(db, password=_password(), has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    as_user(client, user)

    resp = client.post("/v2/me/change-password", json={"current_password": "", "new_password": _password()})

    assert resp.status_code == 400, resp.text
    db.refresh(user)
    assert user.has_password is False


def test_first_password_setup_email_flow_sets_password_revokes_sessions_and_allows_login(
    client, db, monkeypatch, fake_redis
):
    """#401 (R-ACC-104, R-ACC-88): confirmacion por correo para fijar la primera contrasena."""
    sent: list[tuple[str, str]] = []

    async def _capture_setup_email(email, token):
        sent.append((str(email), token))

    monkeypatch.setattr(email_utils, "send_password_setup_email", _capture_setup_email)

    google_user = make_user(db, password=_password(), has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    s1 = auth.create_session(db, str(google_user.id), auth.create_refresh_token({"sub": str(google_user.id)}))
    s2 = auth.create_session(db, str(google_user.id), auth.create_refresh_token({"sub": str(google_user.id)}))

    as_user(client, google_user)
    req_resp = client.post("/v2/me/password-setup-email")
    assert req_resp.status_code == 200, req_resp.text
    assert len(sent) == 1
    assert sent[0][0] == google_user.email
    setup_token = sent[0][1]

    new_password = _password()
    client.cookies.clear()
    confirm_resp = client.post("/v2/auth/reset-password", json={"token": setup_token, "new_password": new_password})
    assert confirm_resp.status_code == 200, confirm_resp.text

    db.expire_all()
    refreshed = db.get(models.User, google_user.id)
    assert refreshed.has_password is True
    assert refreshed.must_change_password is False
    for sid in (s1.id, s2.id):
        sess = db.get(models.UserSession, sid)
        assert sess.is_active is False and sess.revoked_at is not None

    # Replay del mismo token rechazado
    replay = client.post("/v2/auth/reset-password", json={"token": setup_token, "new_password": _password()})
    assert replay.status_code == 400

    # Login con correo y nueva contrasena
    login = client.post("/v2/auth/token", data={"username": google_user.email, "password": new_password})
    assert login.status_code == 200, login.text

    as_user(client, refreshed)
    assert client.get("/v2/me").json()["has_password"] is True
    assert client.post("/v2/me/password-setup-email").status_code == 400


def test_password_setup_email_rejects_user_with_password_impersonation_and_anon(client, db, world, monkeypatch):
    """#401: rechaza con 400 si ya tiene contrasena, 403 en suplantacion y 401 sin sesion."""
    sent: list[str] = []

    async def _capture(email, token):
        sent.append(str(email))

    monkeypatch.setattr(email_utils, "send_password_setup_email", _capture)

    client.cookies.clear()
    assert client.post("/v2/me/password-setup-email").status_code == 401

    user_with_pw = make_user(db, password=_password(), has_password=True)
    as_user(client, user_with_pw)
    assert client.post("/v2/me/password-setup-email").status_code == 400
    assert sent == []

    google_user = make_user(db, password=_password(), has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    as_user(
        client,
        google_user,
        scope="impersonated",
        claims={"admin_user_id": str(world.pa.id)},
    )
    assert client.post("/v2/me/password-setup-email").status_code == 403
    assert sent == []


def test_password_setup_email_rate_limit_and_redis_fail_closed(client, db, monkeypatch, fake_redis):
    """#401: limite de 3 peticiones por hora (429 con Retry-After) y cierre con 503 si Redis cae."""
    async def _capture(email, token):
        return None

    monkeypatch.setattr(email_utils, "send_password_setup_email", _capture)

    google_user = make_user(db, password=_password(), has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    as_user(client, google_user)

    for _ in range(3):
        assert client.post("/v2/me/password-setup-email").status_code == 200

    limited = client.post("/v2/me/password-setup-email")
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0

    fake_redis.raise_errors = True
    other_google = make_user(db, password=_password(), has_password=False, google_sub=f"sub-{secrets.token_hex(8)}")
    as_user(client, other_google)
    assert client.post("/v2/me/password-setup-email").status_code == 503


def test_change_password_without_refresh_cookie_revokes_all_sessions(client, db):
    """R-ACC-82: sin cookie refresh_token se revocan todas las sesiones activas del usuario."""
    current, new = _password(), _password()
    user = make_user(db, password=current)
    s1 = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))
    s2 = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))

    as_user(client, user)
    resp = client.post("/v2/me/change-password", json={"current_password": current, "new_password": new})
    assert resp.status_code == 200, resp.text

    db.expire_all()
    for session_id in (s1.id, s2.id):
        s = db.get(models.UserSession, session_id)
        assert s.is_active is False and s.revoked_at is not None


def test_change_password_wrong_current_keeps_all_sessions_active(client, db):
    current = _password()
    user = make_user(db, password=current)
    r1 = auth.create_refresh_token({"sub": str(user.id)})
    s1 = auth.create_session(db, str(user.id), r1)
    s2 = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))

    as_user(client, user)
    client.cookies.set("refresh_token", r1)

    resp = client.post("/v2/me/change-password", json={"current_password": _password(), "new_password": _password()})
    assert resp.status_code == 400, resp.text

    db.expire_all()
    for session_id in (s1.id, s2.id):
        s = db.get(models.UserSession, session_id)
        assert s.is_active is True and s.revoked_at is None


def test_change_password_with_foreign_refresh_cookie_revokes_all_own_sessions_only(client, db):
    current, new = _password(), _password()
    user = make_user(db, password=current)
    other_user = make_user(db)

    s1 = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))
    s2 = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))
    foreign_refresh = auth.create_refresh_token({"sub": str(other_user.id)})
    foreign_session = auth.create_session(db, str(other_user.id), foreign_refresh)

    as_user(client, user)
    client.cookies.set("refresh_token", foreign_refresh)

    resp = client.post("/v2/me/change-password", json={"current_password": current, "new_password": new})
    assert resp.status_code == 200, resp.text

    db.expire_all()
    for session_id in (s1.id, s2.id):
        s = db.get(models.UserSession, session_id)
        assert s.is_active is False and s.revoked_at is not None
    refreshed_foreign = db.get(models.UserSession, foreign_session.id)
    assert refreshed_foreign.is_active is True and refreshed_foreign.revoked_at is None


def test_change_password_revokes_sessions_in_same_transaction(client, db, monkeypatch):
    """R-ACC-82: el cambio de hash y la revocacion de sesiones ocurren en un unico commit."""
    current, new = _password(), _password()
    user = make_user(db, password=current)
    old_hash = user.hashed_password
    current_refresh = auth.create_refresh_token({"sub": str(user.id)})
    other_refresh = auth.create_refresh_token({"sub": str(user.id)})
    current_session = auth.create_session(db, str(user.id), current_refresh)
    other_session = auth.create_session(db, str(user.id), other_refresh)

    as_user(client, user)
    client.cookies.set("refresh_token", current_refresh)

    real_commit = db.commit
    seen: list[tuple[bool, bool, bool]] = []

    def _spy_commit():
        db.flush()
        password_changed = db.query(models.User.hashed_password).filter_by(id=user.id).scalar() != old_hash
        other_is_active, other_revoked_at = (
            db.query(models.UserSession.is_active, models.UserSession.revoked_at)
            .filter_by(id=other_session.id)
            .one()
        )
        current_is_active = db.query(models.UserSession.is_active).filter_by(id=current_session.id).scalar()
        seen.append((password_changed, other_is_active is False and other_revoked_at is not None, current_is_active is True))
        return real_commit()

    monkeypatch.setattr(db, "commit", _spy_commit)

    resp = client.post("/v2/me/change-password", json={"current_password": current, "new_password": new})
    assert resp.status_code == 200, resp.text
    assert seen == [(True, True, True)]


# --- /v2/users/{id} ---


def test_read_user_platform_admin_ok_and_404(client, world):
    as_user(client, world.pa)

    ok = client.get(f"/v2/users/{world.worker_b.id}")
    missing = client.get(f"/v2/users/{uuid.uuid4()}")

    assert ok.status_code == 200, ok.text
    assert ok.json()["id"] == str(world.worker_b.id)
    assert missing.status_code == 404, missing.text
    assert missing.json()["detail"] == "User not found"


def test_manager_reads_worker_of_active_company(client, world):
    """R-ACC-61: el manager lee a los usuarios de su empresa activa."""
    as_user(client, world.manager_a, world.company_a)

    resp = client.get(f"/v2/users/{world.worker_a.id}")

    assert resp.status_code == 200, resp.text


def test_manager_cannot_read_user_of_other_company(client, world):
    """R-ACC-61: un manager de A recibe 403 ante un usuario que solo pertenece a B."""
    as_user(client, world.manager_a, world.company_a)

    resp = client.get(f"/v2/users/{world.worker_b.id}")

    assert resp.status_code == 403, resp.text


def test_manager_gets_403_before_404(client, world):
    as_user(client, world.manager_a, world.company_a)

    assert client.get(f"/v2/users/{uuid.uuid4()}").status_code == 403


def test_worker_cannot_read_other_users(client, world):
    as_user(client, world.worker_a, world.company_a)

    assert client.get(f"/v2/users/{world.manager_a.id}").status_code == 403


def test_read_user_requires_auth(client, world):
    client.cookies.clear()

    assert client.get(f"/v2/users/{world.worker_a.id}").status_code == 401


# --- /v2/admin/users ---


@pytest.mark.parametrize("actor", ["worker_a", "manager_a"])
@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", "/v2/admin/users", None),
        ("POST", "/v2/admin/users", {"email": "x@demo.com", "send_email": False}),
        ("GET", "/v2/admin/users/{id}", None),
        ("PUT", "/v2/admin/users/{id}", {"first_name": "X"}),
        ("PUT", "/v2/admin/users/{id}/status?is_active=false", None),
        ("POST", "/v2/admin/users/{id}/reset-password-email", None),
        ("POST", "/v2/admin/users/{id}/reset-2fa", None),
    ],
)
def test_admin_users_reject_non_platform_admin_with_403(client, world, actor, method, path, body):
    """R-ACC-25: un no-PA recibe 403 en /admin/users."""
    as_user(client, getattr(world, actor), world.company_a)

    resp = client.request(method, path.replace("{id}", str(world.worker_b.id)), json=body)

    assert resp.status_code == 403, resp.text


def test_admin_list_and_read_users(client, world):
    as_user(client, world.pa)

    listing = client.get("/v2/admin/users", params={"skip": 0, "limit": 100})
    detail = client.get(f"/v2/admin/users/{world.worker_a.id}")
    missing = client.get(f"/v2/admin/users/{uuid.uuid4()}")

    assert listing.status_code == 200, listing.text
    assert {u["id"] for u in listing.json()} >= {str(world.pa.id), str(world.worker_a.id)}
    assert detail.status_code == 200 and detail.json()["email"] == world.worker_a.email
    assert missing.status_code == 404 and missing.json()["detail"] == "User not found"


def test_admin_list_users_paginates_without_skipping_or_repeating(client, db, world):
    as_user(client, world.pa)
    # Fecha antigua: en PostgreSQL otros tests confirman usuarios ajenos (#667),
    # asi que estos 4 deben ordenar antes que cualquier usuario de la base.
    created_at = datetime(1900, 1, 1, tzinfo=UTC)
    own = []
    for _ in range(4):
        user = make_user(db, email=f"{secrets.token_urlsafe(12)}@test.com")
        user.created_at = created_at
        own.append(user)
    db.commit()
    expected_ids = sorted(str(user.id) for user in own)

    first_page = client.get("/v2/admin/users", params={"skip": 0, "limit": 2})
    second_page = client.get("/v2/admin/users", params={"skip": 2, "limit": 2})

    assert first_page.status_code == 200, first_page.text
    assert second_page.status_code == 200, second_page.text
    assert [user["id"] for user in first_page.json() + second_page.json()] == expected_ids


def test_admin_create_user_without_company(client, db, world, sent_emails):
    """R-ACC-11: solo el PA da de alta usuarios; contrasena aleatoria y cambio obligatorio."""
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": "nuevo@demo.com", "first_name": "Nu", "last_name": "Evo", "send_email": True},
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["email"] == "nuevo@demo.com" and body["first_name"] == "Nu" and body["must_change_password"] is True
    assert sent_emails == [("welcome", "nuevo@demo.com")]
    assert db.query(models.CompanyMember).filter_by(user_id=body["id"]).count() == 0


def test_admin_create_user_with_company_adds_membership(client, db, world, sent_emails):
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": "conempresa@demo.com", "company_id": str(world.company_a.id), "send_email": False},
    )

    assert resp.status_code == 200, resp.text
    member = db.query(models.CompanyMember).filter_by(user_id=resp.json()["id"]).one()
    assert str(member.company_id) == str(world.company_a.id) and member.role == models.CompanyRole.worker
    assert sent_emails == []


def test_admin_create_user_ignores_role_admin(client, db, world, sent_emails):
    """R-ACC-65: POST /v2/admin/users nunca concede el rol de plataforma aunque se envie role=admin."""
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": "no-pa@demo.com", "role": "admin", "send_email": False},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["role"] == "user"
    created = db.get(models.User, resp.json()["id"])
    assert created.role == models.UserRole.user


def test_admin_create_user_duplicate_email_is_400(client, world):
    as_user(client, world.pa)

    resp = client.post("/v2/admin/users", json={"email": world.worker_a.email, "send_email": False})

    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"] == "Email already registered"


def test_admin_create_user_reserved_domain_is_422(client, world):
    """R-ACC-69."""
    as_user(client, world.pa)

    resp = client.post("/v2/admin/users", json={"email": "x@demo.local", "send_email": False})

    assert resp.status_code == 422, resp.text


# --- Alta con empresa sobre el limite del plan (#288, R-MOD-22, R-MOD-26, R-AUD-01) ---

OVER_LIMIT_CODE = "plan_limit_confirmation_required"
HARD_LIMIT_CODE = "plan_hard_limit"
OVER_LIMIT_ACTION = "member.over_limit_confirmed"


def _company_at_plan_limit(db, plan: str, workers: int):
    """Empresa con `settings._platform.plan` y `workers` monitores activos de partida (un responsable)."""
    company = make_company(db, settings={"_platform": {"plan": plan}})
    make_member(db, make_user(db), company, role="manager", is_active=True)
    for _ in range(workers):
        make_member(db, make_user(db), company, role="worker", is_active=True)
    return company


def _user_count_by_email(db, email: str) -> int:
    db.expire_all()
    return db.query(models.User).filter_by(email=email).count()


def _over_limit_audit_rows(db, company):
    db.expire_all()
    return (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == OVER_LIMIT_ACTION, models.AuditLog.company_id == company.id)
        .all()
    )


@pytest.mark.parametrize(("plan", "included"), [("pista_verde", 10), ("pista_azul", 25)])
def test_admin_create_user_over_plan_limit_without_flag_is_409_and_creates_nothing(db, client, world, plan, included):
    """#288 (R-MOD-22, R-ACC-11): el alta con empresa que supera los incluidos da 409 plan_limit sin confirm_over_limit."""
    company = _company_at_plan_limit(db, plan, workers=included)
    email = f"sobrecoste.{plan}@sierra.es"
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(company.id), "send_email": False},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["plan_limit"]["code"] == OVER_LIMIT_CODE
    assert _user_count_by_email(db, email) == 0
    assert _over_limit_audit_rows(db, company) == []


@pytest.mark.parametrize(("plan", "included"), [("pista_verde", 10), ("pista_azul", 25)])
def test_admin_create_user_over_plan_limit_with_flag_creates_membership_and_audits(
    db, client, world, plan, included
):
    """#288 (R-MOD-22, R-AUD-01): con confirm_over_limit=true el alta es 200, crea membresia y audita member.over_limit_confirmed."""
    company = _company_at_plan_limit(db, plan, workers=included)
    email = f"confirmado.{plan}@sierra.es"
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(company.id), "send_email": False, "confirm_over_limit": True},
    )

    assert resp.status_code == 200, resp.text
    created_id = resp.json()["id"]
    assert _user_count_by_email(db, email) == 1
    member = db.query(models.CompanyMember).filter_by(user_id=created_id, company_id=company.id).one()
    assert member.role == models.CompanyRole.worker
    rows = _over_limit_audit_rows(db, company)
    assert len(rows) == 1
    assert rows[0].actor_user_id == world.pa.id
    assert str(rows[0].target_user_id) == created_id


def test_admin_create_user_roja_hard_limit_ignores_confirm_flag(db, client, world):
    """#288 (R-MEM-24, R-MOD-26): Pista Roja en el tope de 50 monitores da 409 plan_hard_limit aunque se confirme."""
    company = _company_at_plan_limit(db, "pista_roja", workers=50)
    email = "tope.roja.admin@sierra.es"
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(company.id), "send_email": False, "confirm_over_limit": True},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["plan_limit"]["code"] == HARD_LIMIT_CODE
    assert _user_count_by_email(db, email) == 0
    assert _over_limit_audit_rows(db, company) == []


# --- Alta con empresa: sin usuario huerfano si la membresia falla (#295, R-ACC-11, R-MOD-26) ---


def test_admin_create_user_unknown_company_is_404_and_leaves_no_orphan(client, db, world, sent_emails):
    """#295 (R-ACC-11): company_id inexistente -> 404; no queda usuario creado ni correo enviado."""
    email = "huerfano.empresa@sierra.es"
    as_user(client, world.pa)

    resp = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(uuid.uuid4()), "send_email": True},
    )

    assert resp.status_code == 404, resp.text
    assert _user_count_by_email(db, email) == 0
    assert sent_emails == []


def test_admin_create_user_retry_after_unknown_company_is_not_duplicate(client, db, world, sent_emails):
    """#295 (R-ACC-11): tras el 404 el mismo correo se puede dar de alta sin 'Email already registered'."""
    email = "reintento.empresa@sierra.es"
    as_user(client, world.pa)
    client.post("/v2/admin/users", json={"email": email, "company_id": str(uuid.uuid4()), "send_email": True})

    resp = client.post("/v2/admin/users", json={"email": email, "send_email": True})

    assert resp.status_code == 200, resp.text
    assert resp.json()["email"] == email
    assert _user_count_by_email(db, email) == 1
    assert sent_emails == [("welcome", email)]


def test_admin_create_user_roja_hard_limit_leaves_no_orphan_and_retry_succeeds(client, db, world, sent_emails):
    """#295 (R-MEM-24, R-MOD-26): tope duro de Pista Roja -> 409 plan_hard_limit, sin usuario ni correo; reintento sin empresa 200."""
    company = _company_at_plan_limit(db, "pista_roja", workers=50)
    email = "huerfano.roja@sierra.es"
    as_user(client, world.pa)

    blocked = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(company.id), "send_email": True},
    )

    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["plan_limit"]["code"] == HARD_LIMIT_CODE
    assert _user_count_by_email(db, email) == 0
    assert sent_emails == []

    retry = client.post("/v2/admin/users", json={"email": email, "send_email": True})

    assert retry.status_code == 200, retry.text
    assert _user_count_by_email(db, email) == 1


@pytest.mark.parametrize("actor", ["manager_a", "worker_a"])
def test_admin_create_user_with_confirm_flag_rejects_non_platform_admin_with_403(client, db, world, actor):
    """R-ACC-25 (#288): confirm_over_limit no abre el alta de usuarios a responsables ni monitores; no crea nada."""
    email = f"no-pa.{actor.replace('_', '-')}@sierra.es"
    as_user(client, getattr(world, actor), world.company_a)

    resp = client.post(
        "/v2/admin/users",
        json={"email": email, "company_id": str(world.company_b.id), "send_email": False, "confirm_over_limit": True},
    )

    assert resp.status_code == 403, resp.text
    assert _user_count_by_email(db, email) == 0


def test_admin_update_user(client, db, world):
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{world.worker_a.id}", json={"first_name": "Cambiado", "is_active": False})

    assert resp.status_code == 200, resp.text
    assert resp.json()["first_name"] == "Cambiado" and resp.json()["is_active"] is False
    db.refresh(world.worker_a)
    assert world.worker_a.is_active is False


def test_admin_update_user_duplicate_email_is_409_case_insensitively(client, db, world):
    as_user(client, world.pa)

    resp = client.put(
        f"/v2/admin/users/{world.worker_a.id}",
        json={"email": f" {world.worker_b.email.upper()} "},
    )

    assert resp.status_code == 409, resp.text
    assert "email" in resp.json()["detail"].lower()
    db.refresh(world.worker_a)
    assert world.worker_a.email != world.worker_b.email


def test_admin_update_user_normalizes_email(client, db, world):
    as_user(client, world.pa)

    resp = client.put(
        f"/v2/admin/users/{world.worker_a.id}",
        json={"email": f"  {world.worker_a.email.upper()}  "},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["email"] == world.worker_a.email.strip().lower()


def test_admin_update_user_unknown_is_404(client, world):
    as_user(client, world.pa)

    assert client.put(f"/v2/admin/users/{uuid.uuid4()}", json={"first_name": "X"}).status_code == 404


def test_admin_cannot_deactivate_self_with_403(client, db, world):
    """R-ACC-31."""
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{world.pa.id}", json={"is_active": False})

    assert resp.status_code == 403, resp.text
    db.refresh(world.pa)
    assert world.pa.is_active is True


def test_admin_cannot_demote_self_with_403(client, world):
    """R-ACC-30."""
    as_user(client, world.pa)

    assert client.put(f"/v2/admin/users/{world.pa.id}", json={"role": "user"}).status_code == 403


def test_admin_cannot_promote_user_to_platform_admin_422(client, db, world):
    """R-ACC-65: ningun endpoint concede el rol admin de plataforma."""
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{world.worker_a.id}", json={"role": "admin"})

    assert resp.status_code == 422, resp.text
    db.refresh(world.worker_a)
    assert world.worker_a.role == models.UserRole.user


def test_admin_cannot_pass_role_admin_even_for_existing_pa_422(client, db, world):
    """R-ACC-65: tampoco se admite role='admin' al actualizar a un PA existente."""
    other_pa = make_user(db, role="admin")
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{other_pa.id}", json={"role": "admin"})

    assert resp.status_code == 422, resp.text
    db.refresh(other_pa)
    assert other_pa.role == models.UserRole.admin


def test_admin_can_demote_other_pa_when_two_active_exist(client, db, world):
    """R-ACC-30 a R-ACC-32: degradar a otro PA a 'user' sigue permitido si queda otro PA activo."""
    other_pa = make_user(db, role="admin")
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{other_pa.id}", json={"role": "user"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["role"] == "user"
    db.refresh(other_pa)
    assert other_pa.role == models.UserRole.user


def test_admin_cannot_leave_platform_without_active_pa_409(client, db, world, monkeypatch):
    """R-ACC-32: si el recuento (bloqueado) indica un unico PA activo, desactivar o degradar a ese PA es 409.

    Via HTTP el actor siempre es un PA activo, asi que el caso solo se alcanza con una carrera: otro PA se
    desactiva entre la autenticacion y el bloqueo. Se simula fijando el recuento a 1.
    """
    target = make_user(db, role="admin")

    async def _one_active(self, *args, **kwargs):
        return 1

    monkeypatch.setattr(SqlAlchemyUserRepository, "count_active_platform_admins", _one_active)
    as_user(client, world.pa)

    demote = client.put(f"/v2/admin/users/{target.id}", json={"role": "user"})
    deactivate = client.put(f"/v2/admin/users/{target.id}/status", params={"is_active": "false"})

    assert demote.status_code == 409, demote.text
    assert deactivate.status_code == 409, deactivate.text
    db.refresh(target)
    assert target.is_active is True and target.role == models.UserRole.admin


def test_admin_set_status_uses_is_active_query(client, db, world):
    as_user(client, world.pa)

    off = client.put(f"/v2/admin/users/{world.worker_a.id}/status", params={"is_active": "false"})
    on = client.put(f"/v2/admin/users/{world.worker_a.id}/status", params={"is_active": "true"})
    missing_param = client.put(f"/v2/admin/users/{world.worker_a.id}/status")

    assert off.status_code == 200, off.text
    assert off.json() == {"message": "Status updated"} or off.json().get("is_active") is False
    assert on.status_code == 200, on.text
    assert missing_param.status_code == 422
    db.refresh(world.worker_a)
    assert world.worker_a.is_active is True


def test_admin_set_status_records_audit_only_on_change(client, db, world):
    as_user(client, world.pa)

    client.put(f"/v2/admin/users/{world.worker_a.id}/status", params={"is_active": "true"})
    unchanged = db.query(models.AuditLog).filter_by(action="user.status_changed").count()
    client.put(f"/v2/admin/users/{world.worker_a.id}/status", params={"is_active": "false"})
    changed = db.query(models.AuditLog).filter_by(action="user.status_changed").count()

    assert unchanged == 0 and changed == 1


def test_admin_deactivating_user_leaves_memberships_and_company_untouched(client, db, world):
    """R-MEM-17 (y R-ACC-10): User.is_active es independiente de CompanyMember.is_active y de Company.is_active."""
    as_user(client, world.pa)

    resp = client.put(f"/v2/admin/users/{world.manager_a.id}/status", params={"is_active": "false"})

    assert resp.status_code == 200, resp.text
    db.expire_all()
    member = db.query(models.CompanyMember).filter_by(user_id=world.manager_a.id).one()
    assert db.get(models.User, world.manager_a.id).is_active is False
    assert member.is_active is True
    assert db.get(models.Company, world.company_a.id).is_active is True


@pytest.mark.parametrize(
    ("method", "path", "params", "action"),
    [
        ("PUT", "/v2/admin/users/{id}/status", {"is_active": "false"}, "user.status_changed"),
        ("POST", "/v2/admin/users/{id}/reset-2fa", None, "2fa_reset"),
    ],
)
def test_admin_user_audit_commits_in_same_transaction_as_change(
    client, db, world, monkeypatch, method, path, params, action
):
    """R-AUD-01: el evento se anade a la misma transaccion del cambio: ningun commit con el cambio sin evento."""
    target = world.worker_a
    target.is_2fa_enabled = True
    target.otp_secret = "cifrado"
    db.commit()
    as_user(client, world.pa)
    real_commit = db.commit
    seen: list[tuple[int, bool]] = []

    def _spy_commit():
        db.flush()  # la sesion de test puede no tener autoflush: hace visible lo pendiente de la transaccion
        audits = db.query(models.AuditLog).filter_by(action=action, target_user_id=target.id).count()
        changed = (target.is_active is False) if "status" in path else (target.is_2fa_enabled is False)
        seen.append((audits, changed))
        return real_commit()

    monkeypatch.setattr(db, "commit", _spy_commit)

    resp = client.request(method, path.replace("{id}", str(target.id)), params=params)

    assert resp.status_code == 200, resp.text
    assert (1, True) in seen
    assert (1, False) not in seen and (0, True) not in seen


def test_admin_status_change_failure_leaves_no_audit_event(client, db, world, monkeypatch):
    """R-AUD-01: si el cambio auditado falla, la transaccion se descarta y no queda evento."""

    async def _boom(self, user):
        raise RuntimeError("fallo al guardar")

    monkeypatch.setattr(SqlAlchemyUserRepository, "save", _boom)
    as_user(client, world.pa)
    commits: list[int] = []
    real_commit = db.commit
    monkeypatch.setattr(db, "commit", lambda: (commits.append(1), real_commit())[1])

    with pytest.raises(RuntimeError):
        client.put(f"/v2/admin/users/{world.worker_a.id}/status", params={"is_active": "false"})
    db.rollback()

    assert commits == []
    assert db.query(models.AuditLog).filter_by(action="user.status_changed").count() == 0
    assert db.get(models.User, world.worker_a.id).is_active is True


def test_admin_reset_password_email(client, db, world, sent_emails):
    as_user(client, world.pa)

    resp = client.post(f"/v2/admin/users/{world.worker_a.id}/reset-password-email")
    missing = client.post(f"/v2/admin/users/{uuid.uuid4()}/reset-password-email")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message": "Password reset and email sent"}
    assert sent_emails == [("reset", world.worker_a.email)]
    db.refresh(world.worker_a)
    assert world.worker_a.must_change_password is True
    assert missing.status_code == 404


def test_admin_reset_password_email_failure_is_500(client, world, monkeypatch):
    async def _boom(email, token):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(email_utils, "send_password_reset_email", _boom)
    as_user(client, world.pa)

    resp = client.post(f"/v2/admin/users/{world.worker_a.id}/reset-password-email")

    assert resp.status_code == 500, resp.text
    assert resp.json()["detail"] == "Failed to send email."


def test_admin_reset_2fa_without_2fa_is_400(client, world):
    as_user(client, world.pa)

    resp = client.post(f"/v2/admin/users/{world.worker_a.id}/reset-2fa")

    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"] == "2FA not enabled for this user"


def test_admin_reset_2fa_disables_and_revokes_sessions(client, db, world):
    target = world.worker_a
    target.is_2fa_enabled = True
    target.otp_secret = "cifrado"
    db.add(models.UserSession(user_id=target.id, refresh_token_hash=secrets.token_hex(32), is_active=True))
    db.commit()
    as_user(client, world.pa)

    resp = client.post(f"/v2/admin/users/{target.id}/reset-2fa")

    assert resp.status_code == 200, resp.text
    db.expire_all()
    refreshed = db.get(models.User, target.id)
    assert refreshed.is_2fa_enabled is False and refreshed.otp_secret is None
    sessions = db.query(models.UserSession).filter_by(user_id=target.id).all()
    assert sessions and all(s.is_active is False and s.revoked_at is not None for s in sessions)
    assert db.query(models.AuditLog).filter_by(action="2fa_reset", target_user_id=target.id).count() == 1


def test_admin_reset_2fa_unknown_user_is_404(client, world):
    as_user(client, world.pa)

    assert client.post(f"/v2/admin/users/{uuid.uuid4()}/reset-2fa").status_code == 404


# --- FOR UPDATE dentro de la misma transaccion ---


def test_platform_admin_count_runs_for_update_before_commit(client, db, world, monkeypatch):
    """R-ACC-32: el recuento con bloqueo ocurre en la sesion de la peticion, antes del commit del cambio."""
    other_pa = make_user(db, role="admin")
    events: list[tuple] = []
    real_count = SqlAlchemyUserRepository.count_active_platform_admins
    real_commit = db.commit

    async def _spy_count(self, *args, **kwargs):
        events.append(("count", kwargs.get("for_update", args[0] if args else False)))
        return await real_count(self, *args, **kwargs)

    def _spy_commit():
        events.append(("commit",))
        return real_commit()

    monkeypatch.setattr(SqlAlchemyUserRepository, "count_active_platform_admins", _spy_count)
    monkeypatch.setattr(db, "commit", _spy_commit)
    as_user(client, world.pa)
    events.clear()

    resp = client.put(f"/v2/admin/users/{other_pa.id}", json={"is_active": False})

    assert resp.status_code == 200, resp.text
    assert ("count", True) in events
    assert events.index(("count", True)) < events.index(("commit",))
