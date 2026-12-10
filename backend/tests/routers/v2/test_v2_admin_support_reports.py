"""Pruebas HTTP de los endpoints de administracion de reportes de soporte (`/v2/admin/support-reports`, #359).

Reglas aplicables:
- R-AUD-06: solo el PA accede; manager y worker reciben 403.
- R-ACC-25: API de administracion bajo /api/v2/admin con comprobacion de PA una sola vez en la entrada del router.
- ADR-0004: aislamiento multiempresa (el PA ve todas las empresas).
- ADR-0005: matriz de permisos (403 en manager, worker y view_as).

Cobertura: listado paginado ordenado por fecha descendente, filtros por estado y tipo,
detalle con asunto, descripcion, URL, technical_detail, user_agent, autor y empresa,
y cambio de estado con auditoria en la misma transaccion.
"""

import uuid
from datetime import UTC, datetime, timedelta

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

LIST = "/v2/admin/support-reports"
BASE = datetime(2026, 4, 1, 10, 0, 0, tzinfo=UTC)


def _report(
    db,
    *,
    user,
    company=None,
    type="manual",
    subject="No carga el parte",
    description="Detalle del problema.",
    url="/dashboard",
    technical_detail=None,
    user_agent="browser-test/1.0",
    status="nuevo",
    minutes=0,
):
    row = models.SupportReport(
        id=uuid.uuid4(),
        user_id=user.id,
        company_id=company.id if company is not None else None,
        type=type,
        subject=subject,
        description=description,
        url=url,
        technical_detail=technical_detail,
        user_agent=user_agent,
        status=status,
        created_at=BASE + timedelta(minutes=minutes),
    )
    db.add(row)
    db.commit()
    return row


def _pa(client, db, **claims):
    pa = make_user(db, role="admin")
    as_user(client, pa, claims={"is_admin": True, **claims})
    return pa


# --- Acceso ---


def test_support_reports_admin_without_token_is_401(client, db):
    company = make_company(db)
    worker = make_user(db)
    report = _report(db, user=worker, company=company)
    client.cookies.clear()

    assert client.get(LIST).status_code == 401
    assert client.get(f"{LIST}/{report.id}").status_code == 401
    assert client.patch(f"{LIST}/{report.id}", json={"status": "resuelto"}).status_code == 401


@pytest.mark.parametrize("actor", ["worker", "manager", "pa_view_as_manager", "pa_view_as_worker"])
def test_support_reports_admin_rejects_non_acting_pa_with_403(client, db, actor):
    """R-AUD-06, R-ACC-25 y ADR-0005: solo PA actuando; manager, worker y view_as reciben 403."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    report = _report(db, user=worker, company=company)

    if actor == "worker":
        as_user(client, worker, company, claims={"role": "worker"})
    elif actor == "manager":
        as_user(client, manager, company, claims={"role": "manager"})
    elif actor == "pa_view_as_manager":
        as_user(client, pa, company, claims={"is_admin": True, "view_as": "manager"})
    else:
        as_user(client, pa, company, claims={"is_admin": True, "view_as": "worker"})

    assert client.get(LIST).status_code == 403
    assert client.get(f"{LIST}/{report.id}").status_code == 403
    assert client.patch(f"{LIST}/{report.id}", json={"status": "resuelto"}).status_code == 403
    assert db.query(models.SupportReport).filter_by(id=report.id).one().status == "nuevo"


# --- Listado, orden, formato y multiempresa ---


def test_support_reports_list_empty_for_pa(client, db):
    _pa(client, db)
    resp = client.get(LIST)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"total": 0, "items": []}


def test_support_reports_list_shape_order_desc_and_cross_company(client, db):
    """ADR-0004: el PA ve reportes de todas las empresas (company_id/company_name) y sin empresa (None)."""
    _pa(client, db)
    company_a = make_company(db, name="Escuela Alfa")
    company_b = make_company(db, name="Escuela Beta")
    user_a = make_user(db)
    user_b = make_user(db)

    old_report = _report(
        db,
        user=user_a,
        company=company_a,
        type="manual",
        subject="Error antiguo",
        description="Descripcion antigua",
        url="/list",
        user_agent="ua-1",
        status="nuevo",
        minutes=0,
    )
    mid_report = _report(
        db,
        user=user_b,
        company=None,
        type="error",
        subject=None,
        description=None,
        url="/calendar",
        technical_detail={"endpoint": "/v2/work-logs", "method": "GET", "status": 500, "request_id": "req-1"},
        user_agent="ua-2",
        status="resuelto",
        minutes=5,
    )
    new_report = _report(
        db,
        user=user_b,
        company=company_b,
        type="manual",
        subject="Fallo reciente",
        description="Descripcion reciente",
        url="/dashboard",
        user_agent="ua-3",
        status="nuevo",
        minutes=10,
    )

    resp = client.get(LIST)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 3
    assert [i["id"] for i in body["items"]] == [str(new_report.id), str(mid_report.id), str(old_report.id)]

    first = body["items"][0]
    assert not [k for k in first if any(c.isupper() for c in k)]
    assert set(first) == {
        "id",
        "user_id",
        "user_email",
        "company_id",
        "company_name",
        "type",
        "subject",
        "description",
        "url",
        "technical_detail",
        "user_agent",
        "status",
        "created_at",
    }
    assert first["user_email"] == user_b.email
    assert first["company_id"] == str(company_b.id)
    assert first["company_name"] == "Escuela Beta"
    assert first["subject"] == "Fallo reciente"

    second = body["items"][1]
    assert second["company_id"] is None
    assert second["company_name"] is None
    assert second["technical_detail"] == {
        "endpoint": "/v2/work-logs",
        "method": "GET",
        "status": 500,
        "request_id": "req-1",
    }


# --- Filtros y paginacion ---


def test_support_reports_filters_and_pagination(client, db):
    _pa(client, db)
    company = make_company(db, name="Escuela Filtros")
    worker = make_user(db)

    r1 = _report(db, user=worker, company=company, type="manual", status="nuevo", minutes=1)
    r2 = _report(db, user=worker, company=company, type="error", status="nuevo", minutes=2)
    r3 = _report(db, user=worker, company=company, type="manual", status="resuelto", minutes=3)
    r4 = _report(db, user=worker, company=company, type="error", status="resuelto", minutes=4)

    by_status = client.get(LIST, params={"status": "nuevo"}).json()
    assert by_status["total"] == 2
    assert [i["id"] for i in by_status["items"]] == [str(r2.id), str(r1.id)]

    by_type = client.get(LIST, params={"type": "error"}).json()
    assert by_type["total"] == 2
    assert [i["id"] for i in by_type["items"]] == [str(r4.id), str(r2.id)]

    combined = client.get(LIST, params={"status": "resuelto", "type": "manual"}).json()
    assert combined["total"] == 1
    assert [i["id"] for i in combined["items"]] == [str(r3.id)]

    paged = client.get(LIST, params={"limit": 2, "offset": 1}).json()
    assert paged["total"] == 4
    assert [i["id"] for i in paged["items"]] == [str(r3.id), str(r2.id)]


def test_support_reports_invalid_query_params_return_422(client, db):
    _pa(client, db)
    assert client.get(LIST, params={"status": "invalido"}).status_code == 422
    assert client.get(LIST, params={"type": "otro"}).status_code == 422
    assert client.get(LIST, params={"limit": 0}).status_code == 422
    assert client.get(LIST, params={"limit": 201}).status_code == 422
    assert client.get(LIST, params={"offset": -1}).status_code == 422


# --- Detalle ---


def test_support_report_detail_returns_item_and_404_on_missing(client, db):
    _pa(client, db)
    company = make_company(db, name="Escuela Detalle")
    worker = make_user(db)
    report = _report(
        db,
        user=worker,
        company=company,
        type="error",
        subject="Error 500",
        description="Fallo al guardar",
        url="/manager/shifts",
        technical_detail={"endpoint": "/v2/work-logs", "method": "POST", "status": 500, "request_id": "req-99"},
        user_agent="Mozilla/5.0",
    )

    resp = client.get(f"{LIST}/{report.id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == str(report.id)
    assert body["user_email"] == worker.email
    assert body["company_name"] == "Escuela Detalle"
    assert body["url"] == "/manager/shifts"
    assert body["user_agent"] == "Mozilla/5.0"
    assert body["technical_detail"]["request_id"] == "req-99"

    assert client.get(f"{LIST}/{uuid.uuid4()}").status_code == 404
    assert client.get(f"{LIST}/no-es-uuid").status_code == 422


# --- Cambio de estado y auditoria ---


def test_support_report_patch_status_toggles_and_audits_without_pii(client, db):
    pa = _pa(client, db)
    company = make_company(db, name="Escuela Estado")
    worker = make_user(db)
    report = _report(db, user=worker, company=company, status="nuevo")

    resolve_resp = client.patch(f"{LIST}/{report.id}", json={"status": "resuelto"})
    assert resolve_resp.status_code == 200, resolve_resp.text
    assert resolve_resp.json()["status"] == "resuelto"
    assert db.query(models.SupportReport).filter_by(id=report.id).one().status == "resuelto"

    logs = db.query(models.AuditLog).order_by(models.AuditLog.created_at.asc()).all()
    assert len(logs) == 1
    log = logs[0]
    assert log.action == "support_report.status_changed"
    assert log.actor_user_id == pa.id
    assert log.company_id == company.id
    assert log.target_user_id == worker.id
    assert log.old_value == {"status": "nuevo"}
    assert log.new_value == {"status": "resuelto"}
    assert log.extra_data == {"support_report_id": str(report.id)}
    assert worker.email not in str(log.extra_data)

    # Idempotente: repetir el mismo estado no vuelve a auditar
    same_resp = client.patch(f"{LIST}/{report.id}", json={"status": "resuelto"})
    assert same_resp.status_code == 200
    assert db.query(models.AuditLog).count() == 1

    # Reabrir: resuelto -> nuevo
    reopen_resp = client.patch(f"{LIST}/{report.id}", json={"status": "nuevo"})
    assert reopen_resp.status_code == 200, reopen_resp.text
    assert reopen_resp.json()["status"] == "nuevo"
    assert db.query(models.SupportReport).filter_by(id=report.id).one().status == "nuevo"
    assert db.query(models.AuditLog).count() == 2


def test_support_report_patch_missing_or_invalid_status(client, db):
    _pa(client, db)
    company = make_company(db)
    worker = make_user(db)
    report = _report(db, user=worker, company=company, status="nuevo")

    assert client.patch(f"{LIST}/{uuid.uuid4()}", json={"status": "resuelto"}).status_code == 404
    assert client.patch(f"{LIST}/{report.id}", json={"status": "cerrado"}).status_code == 422
    assert db.query(models.AuditLog).count() == 0
