"""
Resumen del dashboard de empresa (GET /v2/companies/{cid}/dashboard-summary) por HTTP.

Los casos marcados con `# PR-03:` cambian respecto al codigo anterior.
"""

import uuid
from datetime import date
from types import SimpleNamespace

import models
import pytest

from tests.factories import as_user

MSG_NO_ACCESS = "No tienes acceso a esta empresa"


def _seed(db):
    """Datos de partida del dashboard: una empresa, cuatro usuarios, tres miembros y dos turnos de hoy."""
    company = models.Company(
        name=f"Test Dashboard Company {uuid.uuid4().hex[:6]}",
        worklog_definitions={
            "particular": {"unit": "hours", "label": "Particular"},
            "tutorial": {"unit": "days", "label": "Tutorial"},
        },
    )
    db.add(company)
    db.flush()

    manager_user = models.User(
        email=f"mgr_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password="hashed_pass_test",
        first_name="Carlos",
        last_name="Manager",
        role=models.UserRole.user,
    )
    worker_user1 = models.User(
        email=f"w1_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password="hashed_pass_test",
        first_name="Ana",
        last_name="Monitora",
        role=models.UserRole.user,
    )
    worker_user2 = models.User(
        email=f"w2_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password="hashed_pass_test",
        first_name="David",
        last_name="Profesor",
        role=models.UserRole.user,
    )
    unauthorized_user = models.User(
        email=f"unauth_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password="hashed_pass_test",
        first_name="Pedro",
        last_name="Ajeno",
        role=models.UserRole.user,
    )
    db.add_all([manager_user, worker_user1, worker_user2, unauthorized_user])
    db.flush()

    # Memberships con sort_order estricto
    mem_manager = models.CompanyMember(
        user_id=manager_user.id,
        company_id=company.id,
        role=models.CompanyRole.manager,
        is_active=True,
        sort_order=1,
    )
    mem_worker1 = models.CompanyMember(
        user_id=worker_user1.id,
        company_id=company.id,
        role=models.CompanyRole.worker,
        is_active=True,
        sort_order=10,
    )
    mem_worker2 = models.CompanyMember(
        user_id=worker_user2.id,
        company_id=company.id,
        role=models.CompanyRole.worker,
        is_active=True,
        sort_order=20,
    )
    db.add_all([mem_manager, mem_worker1, mem_worker2])
    db.flush()

    today = date.today()
    log_today_w1 = models.WorkLog(
        user_id=worker_user1.id,
        company_id=company.id,
        type="particular",
        start_date=today,
        end_date=today,
        duration=3.0,
        net_amount=75.0,
        gross_amount=90.0,
    )
    log_today_w2 = models.WorkLog(
        user_id=worker_user2.id,
        company_id=company.id,
        type="particular",
        start_date=today,
        end_date=today,
        duration=2.0,
        net_amount=50.0,
        gross_amount=60.0,
    )
    db.add_all([log_today_w1, log_today_w2])
    db.commit()

    return SimpleNamespace(
        company=company,
        manager_user=manager_user,
        worker_user1=worker_user1,
        worker_user2=worker_user2,
        unauthorized_user=unauthorized_user,
    )


@pytest.fixture
def dashboard(db):
    return _seed(db)


def test_get_dashboard_summary_metrics(client, db, dashboard):
    # R-TUR-29: el panel devuelve siempre bruto y neto (total_gross y total_net), sin elegir tipo de precio
    as_user(client, dashboard.manager_user, dashboard.company)
    today = date.today()

    resp = client.get(
        f"/v2/companies/{dashboard.company.id}/dashboard-summary",
        params={"start_date": today.isoformat(), "end_date": today.isoformat()},
    )

    assert resp.status_code == 200, resp.text
    summary = resp.json()

    # Check today metrics
    assert summary["today_metrics"]["today_hours"] == 5.0
    assert summary["today_metrics"]["today_logs_count"] == 2
    assert summary["today_metrics"]["today_active_members_count"] == 2

    # Check period metrics
    assert summary["period_metrics"]["total_hours"] == 5.0
    assert summary["period_metrics"]["total_net"] == 125.0
    assert summary["period_metrics"]["total_gross"] == 150.0

    # Check workers summary follows sort order (manager=1, worker1=10, worker2=20)
    workers = summary["workers_summary"]
    assert len(workers) == 3
    assert workers[0]["user_id"] == str(dashboard.manager_user.id)
    assert workers[1]["user_id"] == str(dashboard.worker_user1.id)
    assert workers[2]["user_id"] == str(dashboard.worker_user2.id)


def test_unauthorized_access_denied(client, db, dashboard):
    as_user(client, dashboard.unauthorized_user, dashboard.company)
    today = date.today()

    resp = client.get(
        f"/v2/companies/{dashboard.company.id}/dashboard-summary",
        params={"start_date": today.isoformat(), "end_date": today.isoformat()},
    )

    # PR-03: sin membresia la empresa responde 403 con MSG_NO_ACCESS (mensaje de access_policy).
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS


def test_period_net_totals_group_by_worker_and_effective_tax_set(client, db):
    """R-TAR-30: agrupa por trabajador y conjunto efectivo de impuestos antes de redondear el neto."""
    from tests.factories import make_company, make_member, make_user

    company = make_company(db, tax_config={"IRPF": 0.15})
    manager = make_user(db)
    worker_a = make_user(db)
    worker_b = make_user(db)
    make_member(
        db,
        manager,
        company,
        role="manager",
        rates_config={"particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {}}},
    )
    make_member(
        db,
        worker_a,
        company,
        role="worker",
        rates_config={"particular": {"base_rate": 10.01, "is_gross": True, "tax_overrides": {}}},
    )
    make_member(
        db,
        worker_b,
        company,
        role="worker",
        rates_config={"particular": {"base_rate": 10.03, "is_gross": True, "tax_overrides": {}}},
    )

    day = date(2026, 4, 10)
    # Worker A: 10 turnos de 1.01 bruto con IRPF 15%.
    # Por turno: 1.01 * 0.85 = 0.8585 -> 0.86 (suma turno a turno = 8.60).
    # Agrupado: 10.10 * 0.85 = 8.585 -> ROUND_HALF_UP = 8.59.
    for _ in range(10):
        db.add(
            models.WorkLog(
                user_id=worker_a.id,
                company_id=company.id,
                type="particular",
                start_date=day,
                end_date=day,
                duration=1.0,
                gross_amount=1.01,
                net_amount=0.86,
                calculation_snapshot={
                    "rate_applied": {"base_rate": 1.01, "is_gross": True},
                    "tax_applied": {"IRPF": 0.15},
                },
            )
        )

    # Worker B: 1 turno de 10.03 bruto con IRPF 15% -> 10.03 * 0.85 = 8.5255 -> 8.53.
    # No se mezcla con worker_a (si se mezclaran: 20.13 * 0.85 = 17.1105 -> 17.11 != 8.59 + 8.53 = 17.12).
    db.add(
        models.WorkLog(
            user_id=worker_b.id,
            company_id=company.id,
            type="particular",
            start_date=day,
            end_date=day,
            duration=1.0,
            gross_amount=10.03,
            net_amount=8.53,
            calculation_snapshot={
                "rate_applied": {"base_rate": 10.03, "is_gross": True},
                "tax_applied": {"IRPF": 0.15},
            },
        )
    )
    db.commit()

    as_user(client, manager, company)
    resp = client.get(
        f"/v2/companies/{company.id}/dashboard-summary",
        params={"start_date": "2026-04-01", "end_date": "2026-04-30"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["period_metrics"]["total_gross"] == 20.13
    assert body["period_metrics"]["total_net"] == 17.12
    by_user = {w["user_id"]: w for w in body["workers_summary"]}
    assert by_user[str(worker_a.id)]["total_net"] == 8.59
    assert by_user[str(worker_b.id)]["total_net"] == 8.53
