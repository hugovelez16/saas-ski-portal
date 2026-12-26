"""
Cantidad por plus "por unidad" en la API de turnos (#548).

Alta individual (POST /v2/work-logs), alta en lote (POST /v2/work-logs/bulk), edicion (PUT /v2/work-logs/{id}) y
vista previa (POST /v2/work-logs/{id}/recalculate-preview) con `extra_data.cantidades`. Tambien la validacion 422.
"""

from datetime import date
from types import SimpleNamespace

import models
import pytest
from src.work_log.application.use_cases.compute_updated_values import recalc_inputs_changed

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

MANAGER_CLAIMS = {"role": "manager"}
OPCIONES = {"nocturnidad": True, "dieta": True}
CASO_CANTIDAD_2 = {"opciones": OPCIONES, "cantidades": {"nocturnidad": 2}}


# --- Helpers ---


def _definitions():
    # Tipo por dias (R-TAR-17): nocturnidad por unidad, dieta fija
    return {
        "tutorial": {
            "unit": "days",
            "label": "Tutorial",
            "fields": [],
            "options": [{"name": "nocturnidad", "per_unit": True}, {"name": "dieta", "per_unit": False}],
        },
    }


def _rates():
    # Tarifa base 100/d con importes de plus; sin impuestos (la empresa usa tax_config {})
    return {
        "tutorial": {
            "base_rate": 100.0,
            "tax_overrides": {},
            "extras": {"nocturnidad": {"value": 15.0}, "dieta": {"value": 10.0}},
        },
    }


def _setup(db):
    company = make_company(db, tax_config={}, worklog_definitions=_definitions())
    manager = make_user(db)
    make_member(db, manager, company, role="manager", rates_config=_rates(), is_gross=False)
    worker = make_user(db)
    make_member(db, worker, company, role="worker", rates_config=_rates(), is_gross=False)
    return company, manager, worker


def _body(worker, company, extra_data):
    """Turno de 3 dias (2026-01-10 a 2026-01-12) de tipo tutorial."""
    return {
        "type": "tutorial",
        "start_date": "2026-01-10",
        "end_date": "2026-01-12",
        "user_id": str(worker.id),
        "company_id": str(company.id),
        "extra_data": extra_data,
    }


def _bulk_body(company, users, extra_data):
    body = _body(users[0], company, extra_data)
    body.pop("user_id")
    body["user_ids"] = [str(u.id) for u in users]
    return body


def _stored_log(db, company, worker):
    """Turno ya guardado con importe 340 (300 base + 2 x 15 nocturnidad + 10 dieta), sin snapshot."""
    return make_work_log(
        db,
        worker,
        company,
        type="tutorial",
        start_date=date(2026, 1, 10),
        end_date=date(2026, 1, 12),
        start_time=None,
        end_time=None,
        net_amount=340.0,
        extra_data=CASO_CANTIDAD_2,
    )


def _extras_detail(resp_json):
    return resp_json["calculation_snapshot"]["calculations"]["extras_detail"]


# --- POST /work-logs (alta individual) ---


def test_post_por_unidad_con_cantidad_calcula_y_guarda_cantidades(client, db):
    # R-TUR-17 / #548 regla 7: caso de la issue: 300 + 2 x 15 + 10 = 340 y se guarda extra_data.cantidades
    company, manager, worker = _setup(db)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company, CASO_CANTIDAD_2))

    assert resp.status_code == 201, resp.text
    assert resp.json()["net_amount"] == 340.0
    assert resp.json()["extra_data"]["cantidades"] == {"nocturnidad": 2}
    # #548 regla 4: el snapshot incluye extras_detail con la cantidad usada
    assert _extras_detail(resp.json())["nocturnidad"]["quantity"] == 2.0
    assert _extras_detail(resp.json())["nocturnidad"]["amount"] == 30.0


def test_post_sin_cantidades_usa_duracion(client, db):
    # R-TUR-17 / #548 regla 1: sin cantidad el plus por unidad vale 15 x 3 dias = 45, neto 355
    company, manager, worker = _setup(db)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company, {"opciones": OPCIONES}))

    assert resp.status_code == 201, resp.text
    assert resp.json()["net_amount"] == 355.0


def test_post_cantidad_null_se_acepta_como_ausente(client, db):
    # #548 regla 7: cantidades null se acepta como ausente y el plus usa la duracion
    company, manager, worker = _setup(db)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        "/v2/work-logs",
        json=_body(worker, company, {"opciones": OPCIONES, "cantidades": None}),
    )

    assert resp.status_code == 201, resp.text
    assert resp.json()["net_amount"] == 355.0


@pytest.mark.parametrize(
    "cantidades",
    [{"nocturnidad": -1}, {"nocturnidad": 1001}, {"nocturnidad": "2"}, {"nocturnidad": True}, [2]],
    ids=["negativo", "superior-1000", "cadena", "bool", "lista"],
)
def test_post_cantidad_invalida_devuelve_422(client, db, cantidades):
    # #548 regla 7 / R-TUR-17: cantidad no valida en el alta individual -> 422
    company, manager, worker = _setup(db)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        "/v2/work-logs",
        json=_body(worker, company, {"opciones": OPCIONES, "cantidades": cantidades}),
    )

    assert resp.status_code == 422, resp.text


# --- POST /work-logs/bulk (alta en lote) ---


def test_bulk_con_cantidad_calcula_cada_turno(client, db):
    # R-TUR-17 / #548 regla 7: el alta en lote calcula cada turno con la cantidad y la guarda
    company, manager, worker_1 = _setup(db)
    worker_2 = make_user(db)
    make_member(db, worker_2, company, role="worker", rates_config=_rates(), is_gross=False)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs/bulk", json=_bulk_body(company, [worker_1, worker_2], CASO_CANTIDAD_2))

    assert resp.status_code == 201, resp.text
    logs = db.query(models.WorkLog).filter(models.WorkLog.company_id == company.id).all()
    assert len(logs) == 2
    for log in logs:
        assert log.net_amount == 340.0
        assert log.extra_data["cantidades"] == {"nocturnidad": 2}


def test_bulk_cantidad_invalida_devuelve_422_y_no_crea_turnos(client, db):
    # #548 regla 7 / R-TUR-17: una cantidad no valida rechaza el lote completo (422) sin crear turnos
    company, manager, worker_1 = _setup(db)
    worker_2 = make_user(db)
    make_member(db, worker_2, company, role="worker", rates_config=_rates(), is_gross=False)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        "/v2/work-logs/bulk",
        json=_bulk_body(company, [worker_1, worker_2], {"opciones": OPCIONES, "cantidades": {"nocturnidad": -1}}),
    )

    assert resp.status_code == 422, resp.text
    assert db.query(models.WorkLog).filter(models.WorkLog.company_id == company.id).count() == 0


# --- PUT /work-logs/{id} (edicion) ---


def test_put_solo_descripcion_no_cambia_el_importe(client, db):
    # R-TUR-19 / #548 regla 8: editar solo la descripcion de un turno con cantidad no cambia net_amount
    company, manager, worker = _setup(db)
    log = _stored_log(db, company, worker)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.put(f"/v2/work-logs/{log.id}", json={"description": "Correccion de texto"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["net_amount"] == 340.0


def test_put_cambiar_cantidad_de_2_a_1_recalcula_nocturnidad_15(client, db):
    # R-TUR-19 / #548 regla 8: editar la cantidad de 2 a 1 recalcula: 300 + 15 + 10 = 325
    company, manager, worker = _setup(db)
    log = _stored_log(db, company, worker)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.put(
        f"/v2/work-logs/{log.id}",
        json={"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 1}}},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["net_amount"] == 325.0
    assert resp.json()["extra_data"]["cantidades"] == {"nocturnidad": 1}
    assert _extras_detail(resp.json())["nocturnidad"]["amount"] == 15.0


def test_put_cantidad_invalida_devuelve_422(client, db):
    # #548 regla 7 / R-TUR-17: la edicion con cantidad negativa responde 422
    company, manager, worker = _setup(db)
    log = _stored_log(db, company, worker)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.put(
        f"/v2/work-logs/{log.id}",
        json={"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": -1}}},
    )

    assert resp.status_code == 422, resp.text


# --- POST /work-logs/{id}/recalculate-preview (vista previa) ---


def test_preview_con_nueva_cantidad_devuelve_el_importe_nuevo(client, db):
    # R-TUR-20 / #548 regla 8: la vista previa con cantidad 1 devuelve 325 frente al 340 actual, sin guardar
    company, manager, worker = _setup(db)
    log = _stored_log(db, company, worker)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        f"/v2/work-logs/{log.id}/recalculate-preview",
        json={"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 1}}},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["current_net_amount"] == 340.0
    assert resp.json()["new_net_amount"] == 325.0


def test_preview_de_turno_de_otra_empresa_devuelve_403(client, db):
    # #548 / aislamiento multiempresa: un manager de otra empresa no obtiene la vista previa de este turno (403)
    company_a, manager_a, _ = _setup(db)
    company_b, _, worker_b = _setup(db)
    log_b = _stored_log(db, company_b, worker_b)
    as_user(client, manager_a, company_a, claims=MANAGER_CLAIMS)

    resp = client.post(
        f"/v2/work-logs/{log_b.id}/recalculate-preview",
        json={"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 1}}},
    )

    assert resp.status_code == 403, resp.text


def test_preview_cantidad_invalida_devuelve_422(client, db):
    # #548 regla 7 / R-TUR-20: la vista previa valida la cantidad como la edicion -> 422
    company, manager, worker = _setup(db)
    log = _stored_log(db, company, worker)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        f"/v2/work-logs/{log.id}/recalculate-preview",
        json={"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 1001}}},
    )

    assert resp.status_code == 422, resp.text


# --- Deteccion de cambios que obligan a recalcular (#548 regla 8, caso de uso sin HTTP) ---


def _log_con_extra(extra_data):
    return SimpleNamespace(
        type="tutorial",
        start_time=None,
        end_time=None,
        start_date=date(2026, 1, 10),
        end_date=date(2026, 1, 12),
        extra_data=extra_data,
    )


def test_recalc_inputs_changed_true_si_cambia_la_cantidad():
    # R-TUR-19 / #548 regla 8: cambiar extra_data.cantidades respecto al guardado obliga a recalcular
    log = _log_con_extra(CASO_CANTIDAD_2)

    assert recalc_inputs_changed(log, {"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 1}}}) is True


def test_recalc_inputs_changed_true_si_se_anade_cantidad():
    # R-TUR-19 / #548 regla 8: pasar de sin cantidades a una cantidad obliga a recalcular
    log = _log_con_extra({"opciones": OPCIONES})

    assert recalc_inputs_changed(log, {"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 2}}}) is True


def test_recalc_inputs_changed_false_si_la_cantidad_no_cambia():
    # R-TUR-19 / #548 regla 8: misma cantidad que la guardada no recalcula
    log = _log_con_extra(CASO_CANTIDAD_2)

    assert recalc_inputs_changed(log, {"extra_data": {"opciones": OPCIONES, "cantidades": {"nocturnidad": 2}}}) is False
