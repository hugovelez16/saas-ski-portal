"""
Pruebas HTTP de la consulta y purga de logs de auditoria en la API v2 (`/v2/admin/audit-logs`, #234):
acceso solo PA, filtros, orden, paginacion, catalogo de acciones y purga manual (R-AUD-28).
"""

import uuid
from datetime import datetime, timedelta

import audit
import models

from tests.factories import as_user, make_company, make_member, make_user

BASE = datetime(2026, 3, 10, 12, 0, 0)
LIST = "/v2/admin/audit-logs"
ACTIONS = "/v2/admin/audit-logs/actions"
PREVIEW = "/v2/admin/audit-logs/purge-preview"
PURGE = "/v2/admin/audit-logs/purge"


def _log(db, *, action="company.updated", actor=None, company=None, target=None, minutes=0, **kwargs):
    row = models.AuditLog(
        action=action,
        actor_user_id=actor.id if actor else None,
        company_id=company.id if company else None,
        target_user_id=target.id if target else None,
        created_at=BASE + timedelta(minutes=minutes),
        **kwargs,
    )
    db.add(row)
    db.commit()
    return row


def _pa(client, db, **claims):
    pa = make_user(db, role="admin")
    as_user(client, pa, claims={"is_admin": True, **claims})
    return pa


# --- Acceso ---


def test_audit_logs_without_token_is_401(client):
    client.cookies.clear()
    assert client.get(LIST).status_code == 401
    assert client.get(ACTIONS).status_code == 401


def test_audit_logs_manager_and_worker_are_403(client, db):
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")

    for user, role in ((manager, "manager"), (worker, "worker")):
        as_user(client, user, company, claims={"role": role})
        assert client.get(LIST).status_code == 403
        assert client.get(ACTIONS).status_code == 403


def test_audit_logs_manager_of_company_with_events_is_403(client, db):
    # R-ACC-25, R-ACC-50: un manager de la empresa, aunque esta tenga eventos, no ve la auditoria
    company = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    pa = make_user(db, role="admin")
    event = _log(db, action="company.updated", actor=pa, company=company)
    event_id = str(event.id)

    as_user(client, manager, company, claims={"role": "manager"})
    unfiltered = client.get(LIST)
    filtered = client.get(LIST, params={"company_id": str(company.id)})

    for resp in (unfiltered, filtered):
        assert resp.status_code == 403, resp.text
        assert event_id not in resp.text


def test_audit_logs_pa_in_view_as_is_403(client, db):
    company = make_company(db)
    pa = make_user(db, role="admin")
    for view_as in ("worker", "manager"):
        as_user(client, pa, company, claims={"is_admin": True, "view_as": view_as})
        assert client.get(LIST).status_code == 403
        assert client.get(ACTIONS).status_code == 403


def test_audit_logs_pa_gets_200(client, db):
    _pa(client, db)
    resp = client.get(LIST)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"total": 0, "items": []}


# --- Contenido, orden y filtros ---


def test_audit_logs_item_shape_and_order_desc(client, db):
    pa = _pa(client, db)
    company = make_company(db)
    target = make_user(db)
    old = _log(db, actor=pa, company=company, target=target, minutes=0, old_value={"role": "worker"})
    new = _log(
        db,
        action="member.role_changed",
        actor=pa,
        company=company,
        target=target,
        minutes=5,
        old_value={"role": "worker"},
        new_value={"role": "manager"},
        reason="promocion",
        extra_data={"k": "v"},
    )

    body = client.get(LIST).json()

    assert body["total"] == 2
    assert [i["id"] for i in body["items"]] == [str(new.id), str(old.id)]
    item = body["items"][0]
    assert set(item) == {
        "id",
        "action",
        "created_at",
        "actor_user_id",
        "actor_email",
        "company_id",
        "target_user_id",
        "target_email",
        "old_value",
        "new_value",
        "reason",
        "extra_data",
    }
    assert item["action"] == "member.role_changed"
    assert item["actor_user_id"] == str(pa.id)
    assert item["actor_email"] == pa.email
    assert item["company_id"] == str(company.id)
    assert item["target_user_id"] == str(target.id)
    assert item["target_email"] == target.email
    assert item["new_value"] == {"role": "manager"}
    assert item["reason"] == "promocion"
    assert item["extra_data"] == {"k": "v"}


def test_audit_logs_response_uses_snake_case_keys(client, db):
    # #234: la API v2 expone claves snake_case (sin camelCase)
    pa = _pa(client, db)
    _log(db, actor=pa)
    item = client.get(LIST).json()["items"][0]
    assert not [k for k in item if any(c.isupper() for c in k)]


def test_audit_logs_filter_by_company(client, db):
    pa = _pa(client, db)
    a, b = make_company(db), make_company(db)
    row_a = _log(db, actor=pa, company=a)
    _log(db, actor=pa, company=b)

    body = client.get(LIST, params={"company_id": str(a.id)}).json()

    assert body["total"] == 1
    assert body["items"][0]["id"] == str(row_a.id)


def test_audit_logs_filter_by_actor_and_target(client, db):
    pa = _pa(client, db)
    other = make_user(db, role="admin")
    target = make_user(db)
    row = _log(db, actor=pa, target=target)
    _log(db, actor=other)

    by_actor = client.get(LIST, params={"actor_user_id": str(pa.id)}).json()
    by_target = client.get(LIST, params={"target_user_id": str(target.id)}).json()

    assert [i["id"] for i in by_actor["items"]] == [str(row.id)]
    assert [i["id"] for i in by_target["items"]] == [str(row.id)]


def test_audit_logs_filter_by_action_is_exact(client, db):
    pa = _pa(client, db)
    exact = _log(db, action="member.added", actor=pa)
    _log(db, action="member.added.extra", actor=pa)
    _log(db, action="member", actor=pa)

    body = client.get(LIST, params={"action": "member.added"}).json()

    assert body["total"] == 1
    assert body["items"][0]["id"] == str(exact.id)


def test_audit_logs_filter_by_date_range(client, db):
    pa = _pa(client, db)
    _log(db, actor=pa, minutes=0)
    mid = _log(db, actor=pa, minutes=60)
    _log(db, actor=pa, minutes=120)

    params = {
        "from": (BASE + timedelta(minutes=30)).isoformat(),
        "to": (BASE + timedelta(minutes=90)).isoformat(),
    }
    body = client.get(LIST, params=params).json()

    assert [i["id"] for i in body["items"]] == [str(mid.id)]


def test_audit_logs_from_after_to_is_422(client, db):
    _pa(client, db)
    params = {"from": "2026-03-11T00:00:00", "to": "2026-03-10T00:00:00"}
    resp = client.get(LIST, params=params)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == "'from' no puede ser posterior a 'to'"


def test_audit_logs_mixed_timezone_dates_do_not_fail(client, db):
    pa = _pa(client, db)
    row = _log(db, actor=pa, minutes=0)

    params = {"from": "2026-03-10T11:00:00Z", "to": "2026-03-10T13:00:00"}
    body = client.get(LIST, params=params)

    assert body.status_code == 200, body.text
    assert [i["id"] for i in body.json()["items"]] == [str(row.id)]


def test_audit_logs_invalid_uuid_is_422(client, db):
    _pa(client, db)
    assert client.get(LIST, params={"company_id": "no-es-uuid"}).status_code == 422


# --- Paginacion ---


def test_audit_logs_pagination_total_is_filtered_set(client, db):
    pa = _pa(client, db)
    company = make_company(db)
    for i in range(5):
        _log(db, actor=pa, company=company, minutes=i)
    _log(db, actor=pa, minutes=10)

    page = client.get(LIST, params={"company_id": str(company.id), "limit": 2, "offset": 2}).json()

    assert page["total"] == 5
    assert len(page["items"]) == 2


def test_audit_logs_default_limit_is_50(client, db):
    pa = _pa(client, db)
    for i in range(55):
        db.add(models.AuditLog(action="company.updated", actor_user_id=pa.id, created_at=BASE + timedelta(minutes=i)))
    db.commit()

    body = client.get(LIST).json()

    assert body["total"] == 55
    assert len(body["items"]) == 50


def test_audit_logs_limit_bounds(client, db):
    _pa(client, db)
    assert client.get(LIST, params={"limit": 0}).status_code == 422
    assert client.get(LIST, params={"limit": 201}).status_code == 422
    assert client.get(LIST, params={"limit": 200}).status_code == 200
    assert client.get(LIST, params={"limit": 1}).status_code == 200
    assert client.get(LIST, params={"offset": -1}).status_code == 422
    assert client.get(LIST, params={"offset": 2**40}).status_code == 422
    assert client.get(LIST, params={"action": "x" * 101}).status_code == 422


# --- Eventos antiguos ---


def test_audit_logs_includes_legacy_2fa_reset_with_actor(client, db):
    pa = _pa(client, db)
    victim = make_user(db)
    row = models.AuditLog(
        action="2fa_reset",
        target_user_id=victim.id,
        actor_user_id=pa.id,
        extra_data={"target_email": victim.email},
        created_at=BASE,
    )
    db.add(row)
    db.commit()

    body = client.get(LIST, params={"action": "2fa_reset"}).json()

    assert body["total"] == 1
    assert body["items"][0]["actor_user_id"] == str(pa.id)
    assert body["items"][0]["company_id"] is None


def test_audit_logs_legacy_row_without_actor_has_null_email(client, db):
    _pa(client, db)
    db.add(models.AuditLog(action="2fa_reset", created_at=BASE))
    db.commit()

    item = client.get(LIST).json()["items"][0]

    assert item["actor_user_id"] is None
    assert item["actor_email"] is None
    assert item["target_user_id"] is None
    assert item["target_email"] is None


def test_audit_logs_deleted_target_has_null_target_email(client, db):
    pa = _pa(client, db)
    gone = uuid.uuid4()
    db.add(models.AuditLog(action="user.status_changed", actor_user_id=pa.id, target_user_id=gone, created_at=BASE))
    db.commit()

    item = client.get(LIST).json()["items"][0]

    assert item["target_user_id"] == str(gone)
    assert item["target_email"] is None


def test_audit_logs_survive_deleted_company(client, db):
    pa = _pa(client, db)
    gone = uuid.uuid4()
    db.add(models.AuditLog(action="company.deleted", actor_user_id=pa.id, company_id=gone, created_at=BASE))
    db.commit()

    body = client.get(LIST, params={"company_id": str(gone)}).json()

    assert body["total"] == 1


# --- Catalogo ---


def test_audit_actions_catalog(client, db):
    _pa(client, db)

    resp = client.get(ACTIONS)

    assert resp.status_code == 200
    actions = resp.json()
    assert {
        "company.updated",
        "member.added",
        "user.status_changed",
        "user.platform_admin_granted",
        "impersonation.started",
        "impersonation.ended",
        "audit.purged",
        "2fa_reset",
        "delete_work_log",
    } <= set(actions)
    assert {"create_work_log", "create_work_log_bulk", "update_work_log"} <= set(actions)
    assert all(v in actions for k, v in vars(audit.AuditAction).items() if k.isupper() and isinstance(v, str))
    assert len(actions) == len(set(actions))


# --- Purga manual (R-AUD-28) ---


def test_audit_purge_endpoints_require_platform_admin(client, db):
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")

    client.cookies.clear()
    assert client.get(PREVIEW, params={"before": BASE.isoformat()}).status_code == 401
    assert client.post(PURGE, json={"before": BASE.isoformat()}).status_code == 401

    for user in (manager, worker):
        as_user(client, user, company)
        assert client.get(PREVIEW, params={"before": BASE.isoformat()}).status_code == 403
        assert client.post(PURGE, json={"before": BASE.isoformat()}).status_code == 403

    as_user(client, pa, company, claims={"view_as": "manager"})
    assert client.get(PREVIEW, params={"before": BASE.isoformat()}).status_code == 403
    assert client.post(PURGE, json={"before": BASE.isoformat()}).status_code == 403


def test_audit_purge_validates_date(client, db):
    from datetime import UTC

    _pa(client, db)
    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()

    assert client.get(PREVIEW).status_code == 422
    assert client.get(PREVIEW, params={"before": "no-es-fecha"}).status_code == 422
    assert client.get(PREVIEW, params={"before": future}).status_code == 422
    assert client.post(PURGE, json={"before": future}).status_code == 422


def test_audit_purge_preview_and_execute_keep_audit_purged_record(client, db):
    pa = _pa(client, db)
    old_1 = _log(db, action="company.updated", actor=pa, minutes=-60)
    old_2 = _log(db, action="member.added", actor=pa, minutes=-10)
    exact_cutoff = _log(db, action="company.created", actor=pa, minutes=0)
    newer = _log(db, action="member.removed", actor=pa, minutes=30)
    old_1_id, old_2_id, exact_cutoff_id, newer_id = old_1.id, old_2.id, exact_cutoff.id, newer.id

    cutoff = BASE.isoformat() + "Z"

    preview_resp = client.get(PREVIEW, params={"before": cutoff})
    assert preview_resp.status_code == 200, preview_resp.text
    assert preview_resp.json()["count"] == 2

    purge_resp = client.post(PURGE, json={"before": cutoff, "reason": "Limpieza anual"})
    assert purge_resp.status_code == 200, purge_resp.text
    body = purge_resp.json()
    assert body["deleted_count"] == 2
    assert body["audit_log_id"]

    remaining_ids = {row.id for row in db.query(models.AuditLog).all()}
    assert old_1_id not in remaining_ids
    assert old_2_id not in remaining_ids
    assert exact_cutoff_id in remaining_ids
    assert newer_id in remaining_ids

    purge_row = db.query(models.AuditLog).filter(models.AuditLog.action == "audit.purged").one()
    assert str(purge_row.id) == body["audit_log_id"]
    assert purge_row.actor_user_id == pa.id
    assert purge_row.reason == "Limpieza anual"
    assert purge_row.new_value["deleted_count"] == 2

    # Una purga posterior (hasta ahora) no borra ni cuenta los apuntes audit.purged anteriores
    from datetime import UTC

    later = datetime.now(UTC).isoformat()
    second_preview = client.get(PREVIEW, params={"before": later})
    assert second_preview.status_code == 200
    assert second_preview.json()["count"] == 2  # exact_cutoff + newer, sin contar purge_row

    second_purge = client.post(PURGE, json={"before": later})
    assert second_purge.status_code == 200
    assert second_purge.json()["deleted_count"] == 2

    all_purged = db.query(models.AuditLog).filter(models.AuditLog.action == "audit.purged").all()
    assert len(all_purged) == 2
