"""
GET /api/v2/work-logs/summary por unidad de turno (#339): totales por unidad, unit en by_type
y aislamiento entre empresas.

Sigue el patron de tests/routers/test_work_log_aggregates.py (cliente, as_user y fabricas).
Reglas: R-TUR-25 (totales del servidor sobre el rango completo), R-TUR-29 y R-TAR-30 (bruto y neto
agrupado); aislamiento multiempresa del resumen.
"""

from datetime import date, time
from types import SimpleNamespace

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

MANAGER_CLAIMS = {"role": "manager"}

RANGE_START = "2026-05-01"
RANGE_END = "2026-05-31"

# Definiciones de tipo de turno de la empresa (R-TUR-13): una clave por tipo con su unidad.
DEFS_MIXTA = {
    "por_horas": {"unit": "hours", "label": "Por horas", "options": [], "is_active": True},
    "por_dias": {"unit": "days", "label": "Por dias", "options": [], "is_active": True},
    "fijo": {"unit": "fixed", "label": "Fijo", "options": [], "is_active": True},
}


def _add_log(db, user, company, *, day, end_day=None, type, duration, net=40.0, gross=50.0):
    log = models.WorkLog(
        user_id=user.id,
        company_id=company.id,
        type=type,
        start_date=day,
        end_date=end_day or day,
        start_time=time(9, 0),
        end_time=time(11, 0),
        duration=duration,
        net_amount=net,
        gross_amount=gross,
        extra_data={},
    )
    db.add(log)
    db.commit()
    return log


def _get_summary(client, company_id):
    return client.get(
        "/v2/work-logs/summary",
        params={"company_id": str(company_id), "start_date": RANGE_START, "end_date": RANGE_END},
    )


@pytest.fixture
def mixta(db):
    """Empresa con tipos hours, days y fixed; un turno de cada unidad y un turno days de 3 dias."""
    company = make_company(db, worklog_definitions=DEFS_MIXTA)
    manager = make_user(db)
    worker = make_user(db)
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")

    _add_log(db, worker, company, day=date(2026, 5, 4), type="por_horas", duration=2.0)
    _add_log(
        db,
        worker,
        company,
        day=date(2026, 5, 10),
        end_day=date(2026, 5, 12),
        type="por_dias",
        duration=3.0,
    )
    _add_log(db, manager, company, day=date(2026, 5, 20), type="fijo", duration=8.0)

    return SimpleNamespace(company=company, manager=manager, worker=worker)


def test_empresa_mixta_devuelve_totales_por_unidad(client, db, mixta):
    # #339 contrato API: total_hours solo de hours, total_days de days, fixed_count de fixed,
    # unique_days = dias 4, 10, 11, 12 y 20 (cinco dias distintos)
    as_user(client, mixta.manager, mixta.company, claims=MANAGER_CLAIMS)

    resp = _get_summary(client, mixta.company.id)

    assert resp.status_code == 200, resp.text
    totals = resp.json()["totals"]
    assert totals["logs_count"] == 3
    assert totals["total_hours"] == pytest.approx(2.0)
    assert totals["total_days"] == pytest.approx(3.0)
    assert totals["fixed_count"] == 1
    assert totals["unique_days"] == 5


def test_empresa_mixta_expone_unit_en_by_type(client, db, mixta):
    # #339 contrato API: by_type[i].unit con la unidad de la definicion del tipo
    as_user(client, mixta.manager, mixta.company, claims=MANAGER_CLAIMS)

    resp = _get_summary(client, mixta.company.id)

    assert resp.status_code == 200, resp.text
    units = {item["type"]: item["unit"] for item in resp.json()["by_type"]}
    assert units == {"por_horas": "hours", "por_dias": "days", "fijo": "fixed"}


def test_aislamiento_resumen_de_empresa_a_no_cuenta_turnos_de_empresa_b(client, db):
    # Aislamiento multiempresa (#339): los turnos de B (incluidos los de unidad days y fixed) no entran
    # en totals ni en by_type ni en by_user del resumen de A.
    company_a = make_company(db)  # definicion por defecto: solo "particular" en horas
    manager_a = make_user(db)
    worker_a = make_user(db)
    make_member(db, manager_a, company_a, role="manager")
    make_member(db, worker_a, company_a, role="worker")
    _add_log(db, worker_a, company_a, day=date(2026, 5, 4), type="particular", duration=2.0)
    _add_log(db, manager_a, company_a, day=date(2026, 5, 5), type="particular", duration=1.0)

    company_b = make_company(db, worklog_definitions=DEFS_MIXTA)
    worker_b = make_user(db)
    make_member(db, worker_b, company_b, role="worker")
    _add_log(db, worker_b, company_b, day=date(2026, 5, 6), type="por_horas", duration=10.0)
    _add_log(
        db,
        worker_b,
        company_b,
        day=date(2026, 5, 10),
        end_day=date(2026, 5, 14),
        type="por_dias",
        duration=5.0,
    )
    _add_log(db, worker_b, company_b, day=date(2026, 5, 20), type="fijo", duration=8.0)

    as_user(client, manager_a, company_a, claims=MANAGER_CLAIMS)
    resp = _get_summary(client, company_a.id)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    totals = body["totals"]
    assert totals["logs_count"] == 2
    assert totals["total_hours"] == pytest.approx(3.0)
    assert totals["total_days"] == pytest.approx(0.0)
    assert totals["fixed_count"] == 0
    assert totals["unique_days"] == 2
    assert {item["type"] for item in body["by_type"]} == {"particular"}
    assert sum(item["logs_count"] for item in body["by_type"]) == 2
    assert {item["user_id"] for item in body["by_user"]} == {str(manager_a.id), str(worker_a.id)}
    assert str(worker_b.id) not in {item["user_id"] for item in body["by_user"]}
