"""
Aviso de plus marcado sin importe en la tarifa (#554, R-TAR-18).

POST /v2/work-logs, POST /v2/work-logs/bulk y PUT /v2/work-logs/{id} devuelven `warnings` con un aviso
{"code": "missing_extra_rate", ...} por cada plus marcado en el turno cuyo importe falta en la tarifa del
miembro. Solo avisan: el turno se crea (201) o edita (200) igualmente y el plus no suma importe.
"""

from datetime import time

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

MISSING_EXTRA_CODE = "missing_extra_rate"
MISSING_IDIOMA_MESSAGE = "El plus 'Idioma' no tiene importe en la tarifa y no se ha sumado al turno"
MANAGER_CLAIMS = {"role": "manager"}


# --- Helpers ---


def _definitions():
    return {
        "particular": {
            "unit": "hours",
            "label": "Particular",
            "fields": [],
            "options": [{"name": "Idioma", "per_unit": False}],
        },
    }


def _company(db):
    return make_company(db, worklog_definitions=_definitions())


def _rates(extras=None):
    rate = {"base_rate": 20.0, "tax_overrides": {}}
    if extras is not None:
        rate["extras"] = extras
    return {"particular": rate}


def _member(db, company, *, role="worker", extras=None):
    user = make_user(db)
    make_member(db, user, company, role=role, rates_config=_rates(extras), is_gross=False)
    return user


def _body(user, company, **extra):
    """Turno de 1 h (10:00-11:00 del 2026-01-10) calculado por tarifa, con el plus Idioma marcado."""
    body = {
        "type": "particular",
        "start_date": "2026-01-10",
        "end_date": "2026-01-10",
        "start_time": "10:00:00",
        "end_time": "11:00:00",
        "user_id": str(user.id),
        "company_id": str(company.id),
        "extra_data": {"opciones": {"Idioma": True}},
    }
    body.update(extra)
    return body


def _bulk_body(company, users):
    body = _body(users[0], company)
    body.pop("user_id")
    body["user_ids"] = [str(u.id) for u in users]
    return body


def _missing_idioma_warning(user_id=None):
    return {
        "code": MISSING_EXTRA_CODE,
        "message": MISSING_IDIOMA_MESSAGE,
        "conflicting_log_ids": [],
        "user_id": str(user_id) if user_id is not None else None,
    }


# --- POST /work-logs ---


def test_post_marked_plus_without_amount_warns_and_adds_no_amount(client, db):
    # R-TAR-18: el plus sin importe avisa, el turno se crea y el importe es el del turno sin plus (1 h x 20)
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    assert resp.json()["warnings"] == [_missing_idioma_warning()]
    assert resp.json()["net_amount"] == 20.0


def test_post_marked_plus_with_amount_adds_amount_and_no_warning(client, db):
    # R-TAR-18: con importe en la tarifa el plus suma y no hay aviso
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company, extras={"Idioma": {"value": 5.0}})
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    assert resp.json()["warnings"] == []
    assert resp.json()["net_amount"] == 25.0


def test_post_unmarked_plus_without_amount_does_not_warn(client, db):
    # R-TAR-18: un plus no marcado sin importe no genera aviso
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company, extra_data={"opciones": {"Idioma": False}}))

    assert resp.status_code == 201, resp.text
    assert resp.json()["warnings"] == []
    assert resp.json()["net_amount"] == 20.0


# --- PUT /work-logs/{id} ---


def test_put_description_keeps_missing_extra_warning_from_saved_snapshot(client, db):
    # R-TAR-18 / R-TUR-19: editar solo la descripcion conserva el snapshot y el aviso sale del snapshot guardado
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)
    created = client.post("/v2/work-logs", json=_body(worker, company))
    assert created.status_code == 201, created.text
    log_id = created.json()["id"]

    resp = client.put(f"/v2/work-logs/{log_id}", json={"description": "Clase en ingles"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["warnings"] == [_missing_idioma_warning()]


def test_put_end_time_recalculation_warns_about_marked_plus_without_amount(client, db):
    # R-TAR-18: al recalcular (cambio de end_time) el plus marcado sin importe vuelve a avisar
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log = make_work_log(
        db,
        worker,
        company,
        start_time=time(9, 0),
        end_time=time(10, 0),
        extra_data={"opciones": {"Idioma": True}},
    )
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.put(f"/v2/work-logs/{log.id}", json={"end_time": "11:00:00"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["warnings"] == [_missing_idioma_warning()]


# --- POST /work-logs/bulk ---


def test_bulk_warns_once_per_user_with_user_id(client, db):
    # R-TAR-18: un aviso por usuario con su user_id cuando ambos tienen el plus marcado sin importe
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker_1 = _member(db, company)
    worker_2 = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs/bulk", json=_bulk_body(company, [worker_1, worker_2]))

    assert resp.status_code == 201, resp.text
    warnings = resp.json()["warnings"]
    assert len(warnings) == 2
    by_user = {w["user_id"]: w for w in warnings}
    assert by_user[str(worker_1.id)] == _missing_idioma_warning(user_id=worker_1.id)
    assert by_user[str(worker_2.id)] == _missing_idioma_warning(user_id=worker_2.id)
