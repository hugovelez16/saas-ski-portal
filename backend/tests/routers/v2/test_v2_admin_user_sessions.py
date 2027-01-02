"""Pruebas HTTP de sesiones de usuario desde administracion (#745).

Endpoints (prefijo `/v2/admin/users/{user_id}/sessions`):
- `GET` lista las sesiones del usuario.
- `DELETE .../{session_id}` revoca una sesion.
- `DELETE ...` revoca todas las sesiones vivas del usuario.

Reglas: R-ACC-25 (guarda PA en la entrada de `/v2/admin`), R-ACC-61 (aislamiento por empresa),
R-ACC-66 (suplantacion de solo lectura), R-ACC-122 (refresh de sesion deslizante), R-ACC-126 (consulta y
cierre por el PA), R-AUD-01 (evento en la misma transaccion), R-AUD-42 y R-AUD-43 (eventos). Cuerpos y respuestas en snake_case (ADR-0008).
Las huellas y los tokens se generan en cada test.
"""

import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import auth
import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

REFRESH_URL = "/v2/auth/refresh-token"
SESSION_KEYS = {"id", "device_name", "ip_address", "is_active", "revoked_at", "last_active", "created_at"}
REVOKED_ACTION = "user.sessions_revoked"
VIEWED_ACTION = "user.sessions_viewed"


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
    return SimpleNamespace(
        pa=pa,
        company_a=company_a,
        company_b=company_b,
        manager_a=manager_a,
        worker_a=worker_a,
        worker_b=worker_b,
    )


def _session(db, user, **overrides) -> models.UserSession:
    now = datetime.now(UTC)
    values = {
        "user_id": user.id,
        "refresh_token_hash": secrets.token_hex(32),
        "is_active": True,
        "last_active": now,
        "created_at": now,
        "expires_at": now + timedelta(days=30),
    }
    values.update(overrides)
    row = models.UserSession(**values)
    db.add(row)
    db.commit()
    return row


def _url(user_id, session_id=None) -> str:
    base = f"/v2/admin/users/{user_id}/sessions"
    return base if session_id is None else f"{base}/{session_id}"


def _request(kind: str, user_id, session_id) -> tuple[str, str]:
    """Devuelve (metodo, url) de cada uno de los tres endpoints."""
    if kind == "list":
        return "GET", _url(user_id)
    if kind == "revoke-one":
        return "DELETE", _url(user_id, session_id)
    return "DELETE", _url(user_id)


KINDS = ["list", "revoke-one", "revoke-all"]


def _audits(db, action: str, target) -> list[models.AuditLog]:
    db.expire_all()
    return db.query(models.AuditLog).filter_by(action=action, target_user_id=target.id).all()


def _count_action(db, action: str) -> int:
    db.expire_all()
    return db.query(models.AuditLog).filter_by(action=action).count()


def _revoked_at_snapshot(db, session_id):
    """Lee `revoked_at` desde BD antes de una peticion (misma lectura antes y despues, sin depender de la zona horaria)."""
    db.expire_all()
    return db.get(models.UserSession, session_id).revoked_at


def _refresh(client, token: str):
    client.cookies.clear()
    client.cookies.set("refresh_token", token)
    return client.post(REFRESH_URL)


def _login_as(client, world, actor: str):
    if actor == "worker":
        as_user(client, world.worker_a, world.company_a)
    elif actor == "manager":
        as_user(client, world.manager_a, world.company_a)
    else:
        # PA suplantando a worker_a: scope impersonated con claim admin_user_id.
        as_user(
            client,
            world.worker_a,
            world.company_a,
            scope="impersonated",
            claims={"admin_user_id": str(world.pa.id)},
        )


# --- GET /v2/admin/users/{user_id}/sessions ---


def test_list_sessions_sorted_by_last_active_desc_with_exact_keys(client, db, world):
    # #745: lista ordenada por last_active descendente, con exactamente las claves publicas (sin huellas).
    target = world.worker_a
    now = datetime.now(UTC)
    old = _session(db, target, last_active=now - timedelta(days=3), device_name="Dispositivo antiguo")
    recent = _session(db, target, last_active=now - timedelta(hours=2))
    middle = _session(db, target, last_active=now - timedelta(days=1))
    as_user(client, world.pa)

    resp = client.get(_url(target.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [row["id"] for row in body] == [str(recent.id), str(middle.id), str(old.id)]
    assert all(set(row) == SESSION_KEYS for row in body)
    assert old.refresh_token_hash not in resp.text
    assert "refresh_token" not in resp.text


def test_list_sessions_includes_revoked_with_inactive_flag(client, db, world):
    # #745: las revocadas aparecen con is_active false y revoked_at relleno.
    target = world.worker_a
    revoked_at = datetime.now(UTC) - timedelta(hours=1)
    revoked = _session(db, target, is_active=False, revoked_at=revoked_at)
    as_user(client, world.pa)

    resp = client.get(_url(target.id))

    assert resp.status_code == 200, resp.text
    row = next(r for r in resp.json() if r["id"] == str(revoked.id))
    assert row["is_active"] is False
    assert row["revoked_at"] is not None


def test_list_sessions_expired_active_row_reports_inactive(client, db, world):
    # #745: is_active true en BD con expires_at pasado se muestra como is_active false.
    target = world.worker_a
    expired = _session(db, target, expires_at=datetime.now(UTC) - timedelta(minutes=1))
    as_user(client, world.pa)

    resp = client.get(_url(target.id))

    assert resp.status_code == 200, resp.text
    row = next(r for r in resp.json() if r["id"] == str(expired.id))
    assert row["is_active"] is False


def test_list_sessions_excludes_other_users_sessions(client, db, world):
    # R-ACC-61 / #745: solo sesiones del usuario consultado.
    mine = _session(db, world.worker_a)
    other = _session(db, world.worker_b)
    as_user(client, world.pa)

    resp = client.get(_url(world.worker_a.id))

    assert resp.status_code == 200, resp.text
    ids = {row["id"] for row in resp.json()}
    assert str(mine.id) in ids
    assert str(other.id) not in ids


def test_list_sessions_audits_view_without_ip_or_device(client, db, world):
    # R-AUD-01 / #745: user.sessions_viewed con actor PA, sin company_id, y sin IP ni dispositivo en la auditoria.
    target = world.worker_a
    device = f"dispositivo-{secrets.token_hex(4)}"
    _session(db, target, device_name=device, ip_address="203.0.113.77")
    _session(db, target)
    as_user(client, world.pa)

    resp = client.get(_url(target.id))

    assert resp.status_code == 200, resp.text
    audits = _audits(db, VIEWED_ACTION, target)
    assert len(audits) == 1
    row = audits[0]
    assert row.actor_user_id == world.pa.id
    assert row.company_id is None
    assert row.extra_data == {"session_count": 2}
    blob = json.dumps([row.extra_data, row.old_value, row.new_value])
    assert "203.0.113.77" not in blob
    assert device not in blob


def test_list_sessions_returns_no_data_when_audit_fails(client, db, world, monkeypatch):
    # R-AUD-42: si no se puede confirmar el evento de consulta, la peticion falla y no devuelve sesiones.
    target = world.worker_a
    _session(db, target)
    as_user(client, world.pa)

    def _boom():
        raise RuntimeError("fallo al confirmar")

    monkeypatch.setattr(db, "commit", _boom)

    with pytest.raises(RuntimeError):
        client.get(_url(target.id))
    db.rollback()

    assert _audits(db, VIEWED_ACTION, target) == []


# --- DELETE /v2/admin/users/{user_id}/sessions/{session_id} ---


def test_revoke_one_session_marks_it_and_keeps_others_alive(client, db, world):
    # #745 / R-AUD-01: revoca una sesion, las demas siguen vivas y queda user.sessions_revoked con session_ids.
    target = world.worker_a
    victim = _session(db, target)
    keep = _session(db, target)
    as_user(client, world.pa)

    resp = client.delete(_url(target.id, victim.id))

    assert resp.status_code == 200, resp.text
    db.expire_all()
    revoked = db.get(models.UserSession, victim.id)
    assert revoked.is_active is False
    assert revoked.revoked_at is not None
    assert db.get(models.UserSession, keep.id).is_active is True
    audits = _audits(db, REVOKED_ACTION, target)
    assert len(audits) == 1
    assert audits[0].actor_user_id == world.pa.id
    assert audits[0].company_id is None
    assert audits[0].extra_data == {"session_ids": [str(victim.id)]}


def test_revoked_session_refresh_token_stops_working(client, db, world):
    # R-ACC-122 / #745: tras revocar la sesion, su refresh token responde 401.
    target = world.worker_a
    token = auth.create_refresh_token({"sub": str(target.id)})
    session = auth.create_session(db, str(target.id), token)
    first = _refresh(client, token)
    assert first.status_code == 200, first.text
    live_token = first.cookies.get("refresh_token")
    assert live_token, "el refresh debe emitir la cookie rotada para poder probar el corte"
    as_user(client, world.pa)

    resp = client.delete(_url(target.id, session.id))

    assert resp.status_code == 200, resp.text
    assert _refresh(client, live_token).status_code == 401


def _switch_scope(client, world, user, refresh: str | None):
    """switch-scope con access token vigente y, opcionalmente, la cookie de refresh."""
    as_user(client, user, world.company_a)
    if refresh is not None:
        client.cookies.set("refresh_token", refresh)
    return client.post("/v2/auth/switch-scope", json={"company_id": str(world.company_a.id)})


def _session_rows(db) -> int:
    db.expire_all()
    return db.query(models.UserSession).count()


def test_switch_scope_without_refresh_cookie_is_401_and_creates_no_session(client, db, world):
    # R-ACC-127: un access token vigente sin cookie de refresh no abre una sesion.
    rows_before = _session_rows(db)

    resp = _switch_scope(client, world, world.worker_a, None)

    assert resp.status_code == 401, resp.text
    assert _session_rows(db) == rows_before


@pytest.mark.parametrize("kind", ["revoke-one", "revoke-all"])
def test_switch_scope_cannot_reopen_a_session_closed_by_platform_admin(client, db, world, kind):
    # R-ACC-127: tras el cierre por el PA, switch-scope responde 401 y no crea ninguna sesion.
    target = world.worker_a
    token = auth.create_refresh_token({"sub": str(target.id)})
    session = auth.create_session(db, str(target.id), token)
    as_user(client, world.pa)
    closed = client.delete(_request(kind, target.id, session.id)[1])
    assert closed.status_code == 200, closed.text
    rows_before = _session_rows(db)

    resp = _switch_scope(client, world, target, token)

    assert resp.status_code == 401, resp.text
    assert _session_rows(db) == rows_before


def test_switch_scope_with_refresh_of_another_user_is_401(client, db, world):
    # R-ACC-127: la sesion viva debe ser del mismo usuario; la ajena no se toca.
    token = auth.create_refresh_token({"sub": str(world.worker_b.id)})
    foreign = auth.create_session(db, str(world.worker_b.id), token)
    rows_before = _session_rows(db)

    resp = _switch_scope(client, world, world.worker_a, token)

    assert resp.status_code == 401, resp.text
    assert _session_rows(db) == rows_before
    assert db.get(models.UserSession, foreign.id).is_active is True


def test_revoke_one_already_revoked_is_200_keeps_timestamp_and_no_audit(client, db, world):
    # #745: sesion ya revocada -> 200, conserva su revoked_at original y no genera auditoria.
    target = world.worker_a
    row = _session(db, target, is_active=False, revoked_at=datetime.now(UTC) - timedelta(days=2))
    original = _revoked_at_snapshot(db, row.id)
    audits_before = _count_action(db, REVOKED_ACTION)
    as_user(client, world.pa)

    resp = client.delete(_url(target.id, row.id))

    assert resp.status_code == 200, resp.text
    assert _revoked_at_snapshot(db, row.id) == original
    assert _count_action(db, REVOKED_ACTION) == audits_before


def test_revoke_one_session_of_other_user_is_404_without_changes(client, db, world):
    # R-ACC-61 / #745: sesion de otro usuario -> 404, sin cambios y sin auditoria.
    other = _session(db, world.worker_b)
    audits_before = _count_action(db, REVOKED_ACTION)
    as_user(client, world.pa)

    resp = client.delete(_url(world.worker_a.id, other.id))

    assert resp.status_code == 404, resp.text
    db.expire_all()
    assert db.get(models.UserSession, other.id).is_active is True
    assert _count_action(db, REVOKED_ACTION) == audits_before


def test_revoke_one_nonexistent_session_is_404_without_audit(client, db, world):
    # #745: sesion inexistente -> 404 sin auditoria.
    audits_before = _count_action(db, REVOKED_ACTION)
    as_user(client, world.pa)

    resp = client.delete(_url(world.worker_a.id, uuid.uuid4()))

    assert resp.status_code == 404, resp.text
    assert _count_action(db, REVOKED_ACTION) == audits_before


# --- DELETE /v2/admin/users/{user_id}/sessions (todas las vivas) ---


def test_revoke_all_revokes_only_live_sessions_of_that_user(client, db, world):
    # #745 / R-AUD-01: revoca todas las vivas del usuario, no toca revocadas ni ajenas; una sola auditoria.
    target = world.worker_a
    live_1 = _session(db, target)
    live_2 = _session(db, target)
    past = datetime.now(UTC) - timedelta(days=5)
    already = _session(db, target, is_active=False, revoked_at=past)
    other = _session(db, world.worker_b)
    already_snapshot = _revoked_at_snapshot(db, already.id)
    as_user(client, world.pa)

    resp = client.delete(_url(target.id))

    assert resp.status_code == 200, resp.text
    assert resp.json()["revoked_count"] == 2
    db.expire_all()
    assert db.get(models.UserSession, live_1.id).is_active is False
    assert db.get(models.UserSession, live_1.id).revoked_at is not None
    assert db.get(models.UserSession, live_2.id).is_active is False
    assert db.get(models.UserSession, live_2.id).revoked_at is not None
    assert _revoked_at_snapshot(db, already.id) == already_snapshot
    assert db.get(models.UserSession, other.id).is_active is True
    audits = _audits(db, REVOKED_ACTION, target)
    assert len(audits) == 1
    assert audits[0].actor_user_id == world.pa.id
    assert audits[0].company_id is None
    assert set(audits[0].extra_data["session_ids"]) == {str(live_1.id), str(live_2.id)}
    assert len(audits[0].extra_data["session_ids"]) == 2


def test_revoke_all_without_live_sessions_is_noop(client, db, world):
    # #745: sin sesiones vivas -> 200, revoked_count 0 y sin auditoria.
    target = world.worker_a
    _session(db, target, is_active=False, revoked_at=datetime.now(UTC) - timedelta(days=1))
    audits_before = _count_action(db, REVOKED_ACTION)
    as_user(client, world.pa)

    resp = client.delete(_url(target.id))

    assert resp.status_code == 200, resp.text
    assert resp.json()["revoked_count"] == 0
    assert _count_action(db, REVOKED_ACTION) == audits_before


def test_revoke_all_failure_leaves_no_audit_and_keeps_sessions_live(client, db, world, monkeypatch):
    # R-AUD-01 y R-AUD-43: si falla el commit de la revocacion masiva, la auditoria se descarta con ella.
    target = world.worker_a
    live = _session(db, target)
    as_user(client, world.pa)

    def _boom():
        raise RuntimeError("fallo al confirmar")

    monkeypatch.setattr(db, "commit", _boom)

    with pytest.raises(RuntimeError):
        client.delete(_url(target.id))
    db.rollback()

    assert _audits(db, REVOKED_ACTION, target) == []
    assert db.get(models.UserSession, live.id).is_active is True


# --- Usuario inexistente: 404 en los tres endpoints, sin auditoria ---


@pytest.mark.parametrize("kind", KINDS)
def test_unknown_user_is_404_without_audit(client, db, world, kind):
    # #745: usuario inexistente -> 404 en GET, DELETE de una sesion y DELETE masivo; sin auditoria.
    audits_before = db.query(models.AuditLog).count()
    as_user(client, world.pa)
    method, url = _request(kind, uuid.uuid4(), uuid.uuid4())

    resp = client.request(method, url)

    assert resp.status_code == 404, resp.text
    assert db.query(models.AuditLog).count() == audits_before


# --- Permisos: solo PA (R-ACC-25). 403 sin cambios ni auditoria; 401 sin autenticar ---


@pytest.mark.parametrize("actor", ["worker", "manager", "impersonated"])
@pytest.mark.parametrize("kind", KINDS)
def test_non_platform_admin_gets_403_without_changes_or_audit(client, db, world, actor, kind):
    # R-ACC-25, R-ACC-66 y R-ACC-126: worker, manager y PA suplantando reciben 403; no cambia nada ni se audita.
    target = world.worker_a
    live = _session(db, target)
    audits_before = db.query(models.AuditLog).count()
    _login_as(client, world, actor)
    method, url = _request(kind, target.id, live.id)

    resp = client.request(method, url)

    assert resp.status_code == 403, resp.text
    db.expire_all()
    assert db.get(models.UserSession, live.id).is_active is True
    assert db.query(models.AuditLog).count() == audits_before


@pytest.mark.parametrize("kind", KINDS)
def test_manager_of_company_a_gets_403_on_company_b_user(client, db, world, kind):
    # R-ACC-61 / R-ACC-25 / #745: un manager de A no accede a sesiones de un usuario solo de B.
    target = world.worker_b
    live = _session(db, target)
    audits_before = db.query(models.AuditLog).count()
    as_user(client, world.manager_a, world.company_a)
    method, url = _request(kind, target.id, live.id)

    resp = client.request(method, url)

    assert resp.status_code == 403, resp.text
    db.expire_all()
    assert db.get(models.UserSession, live.id).is_active is True
    assert db.query(models.AuditLog).count() == audits_before


@pytest.mark.parametrize("kind", KINDS)
def test_anonymous_gets_401_without_changes(client, db, world, kind):
    # #745: sin autenticar -> 401 y sin cambios.
    target = world.worker_a
    live = _session(db, target)
    audits_before = db.query(models.AuditLog).count()
    client.cookies.clear()
    method, url = _request(kind, target.id, live.id)

    resp = client.request(method, url)

    assert resp.status_code == 401, resp.text
    db.expire_all()
    assert db.get(models.UserSession, live.id).is_active is True
    assert db.query(models.AuditLog).count() == audits_before


# --- Identificadores mal formados: 422 ---


@pytest.mark.parametrize(
    ("method", "template"),
    [
        ("GET", "/v2/admin/users/no-es-uuid/sessions"),
        ("DELETE", "/v2/admin/users/no-es-uuid/sessions"),
        ("DELETE", "/v2/admin/users/{uid}/sessions/no-es-uuid"),
    ],
)
def test_malformed_uuid_is_422(client, world, method, template):
    # #745: identificadores que no son UUID -> 422.
    as_user(client, world.pa)
    url = template.replace("{uid}", str(world.worker_a.id))

    resp = client.request(method, url)

    assert resp.status_code == 422, resp.text
