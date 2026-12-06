"""
Resumen de facturacion por rango (GET /v2/work-logs/billing-summary) por HTTP.

Complementa a test_billing_summary.py. Requiere PostgreSQL: la consulta usa la funcion SQL
`get_billing_summary`. Se salta sin TEST_DATABASE_URL. Los importes son valores guardados
(gross_amount/net_amount) sin calculation_snapshot, asi que total_net es la suma de net_amount.
"""

import secrets
import uuid
from datetime import date
from types import SimpleNamespace

import models
import pytest

from tests.factories import as_user

MANAGER_CLAIMS = {"role": "manager"}
RANGE_PARAMS = {"start_date": "2026-07-01", "end_date": "2026-07-31"}


@pytest.fixture
def range_company(db):
    """Empresa con un manager activo para autenticar las peticiones."""
    company = models.Company(name=f"Test Billing Range {uuid.uuid4().hex[:6]}")
    db.add(company)
    db.flush()

    manager = models.User(
        email=f"range_manager_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password=secrets.token_urlsafe(16),
        first_name="Manager",
        last_name="Range",
        role=models.UserRole.user,
    )
    db.add(manager)
    db.flush()

    db.add(
        models.CompanyMember(
            user_id=manager.id, company_id=company.id, role=models.CompanyRole.manager, is_active=True
        )
    )
    db.commit()
    return SimpleNamespace(company=company, manager=manager)


def _worker(db, company):
    """Usuario trabajador activo en la empresa, sin turnos todavia."""
    user = models.User(
        email=f"range_worker_{uuid.uuid4().hex[:6]}@test.com",
        hashed_password=secrets.token_urlsafe(16),
        first_name="Worker",
        last_name="Range",
        role=models.UserRole.user,
    )
    db.add(user)
    db.flush()
    db.add(
        models.CompanyMember(
            user_id=user.id, company_id=company.id, role=models.CompanyRole.worker, is_active=True
        )
    )
    db.flush()
    return user


def _log(user, company, start, end, duration, gross, net, type_):
    return models.WorkLog(
        user_id=user.id,
        company_id=company.id,
        start_date=start,
        end_date=end,
        duration=duration,
        gross_amount=gross,
        net_amount=net,
        type=type_,
    )


def _get_summary(client, company):
    return client.get(
        "/v2/work-logs/billing-summary",
        params={"company_id": str(company.id), **RANGE_PARAMS},
    )


@pytest.mark.postgres
def test_billing_summary_aggregates_hours_days_logs_and_amounts_by_member_and_type(client, db, range_company):
    # R-TAR-26: por miembro y tipo de turno, en el rango: horas, dias distintos, numero de turnos,
    # total bruto y total neto.
    company = range_company.company
    worker = _worker(db, company)
    db.add_all([
        # Tres turnos del mismo tipo: dos el mismo dia y otro en otro dia.
        _log(worker, company, date(2026, 7, 1), date(2026, 7, 1), 2.0, 100.0, 80.0, "particular"),
        _log(worker, company, date(2026, 7, 1), date(2026, 7, 1), 3.0, 150.0, 120.0, "particular"),
        _log(worker, company, date(2026, 7, 10), date(2026, 7, 10), 1.5, 75.0, 60.0, "particular"),
        # Un turno de otro tipo.
        _log(worker, company, date(2026, 7, 10), date(2026, 7, 10), 4.0, 60.0, 48.0, "tutorial"),
    ])
    db.commit()

    as_user(client, range_company.manager, company, claims=MANAGER_CLAIMS)
    resp = _get_summary(client, company)

    assert resp.status_code == 200, resp.text
    rows = {item["type"]: item for item in resp.json() if item["user_id"] == str(worker.id)}

    particular = rows["particular"]
    assert particular["logs_count"] == 3
    assert particular["unique_days"] == 2
    assert particular["total_hours"] == 6.5  # 2.0 + 3.0 + 1.5
    assert particular["total_gross"] == 325.0  # 100 + 150 + 75
    assert particular["total_net"] == 260.0  # 80 + 120 + 60

    tutorial = rows["tutorial"]
    assert tutorial["logs_count"] == 1
    assert tutorial["unique_days"] == 1
    assert tutorial["total_hours"] == 4.0
    assert tutorial["total_gross"] == 60.0
    assert tutorial["total_net"] == 48.0


@pytest.mark.postgres
def test_billing_summary_includes_logs_overlapping_range_with_full_amounts(client, db, range_company):
    # R-TAR-28: entran los turnos cuyo rango de fechas solapa con el consultado, con su importe
    # completo (no se reparte por dias).
    company = range_company.company
    worker = _worker(db, company)
    db.add_all([
        # Empieza antes del rango (30 jun) y termina dentro (3 jul).
        _log(worker, company, date(2026, 6, 28), date(2026, 7, 3), 8.0, 200.0, 160.0, "particular"),
        # Empieza dentro (25 jul) y termina despues del rango (2 ago).
        _log(worker, company, date(2026, 7, 25), date(2026, 8, 2), 10.0, 300.0, 240.0, "particular"),
        # Totalmente fuera del rango (5-6 ago): no entra.
        _log(worker, company, date(2026, 8, 5), date(2026, 8, 6), 5.0, 50.0, 40.0, "particular"),
    ])
    db.commit()

    as_user(client, range_company.manager, company, claims=MANAGER_CLAIMS)
    resp = _get_summary(client, company)

    assert resp.status_code == 200, resp.text
    rows = [item for item in resp.json() if item["user_id"] == str(worker.id)]
    assert len(rows) == 1
    row = rows[0]
    assert row["type"] == "particular"
    assert row["logs_count"] == 2  # el turno de agosto no entra
    assert row["total_hours"] == 18.0  # 8.0 + 10.0, completos
    assert row["total_gross"] == 500.0  # 200 + 300, sin prorratear
    assert row["total_net"] == 400.0  # 160 + 240, sin prorratear
