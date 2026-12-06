"""
Endpoints de lectura de turnos de la API v2 (#232): /v2/work-logs, /v2/work-logs/summary,
/v2/work-logs/reports, /v2/work-logs/billing-summary y /v2/companies/{id}/daily-report.

Mismos codigos de estado, detail y cabeceras que la v1; las claves JSON son snake_case.
Los casos de billing solo ejercitan la autorizacion (403), que ocurre antes de la consulta SQL.
"""

from datetime import date
from types import SimpleNamespace

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

DAY = date(2026, 6, 10)
RANGO = {"start_date": "2026-06-01", "end_date": "2026-06-30"}
PA_CLAIMS = {"is_admin": True}
MANAGER_CLAIMS = {"role": "manager"}
WORKER_CLAIMS = {"role": "worker"}
MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_PA_SIN_EMPRESA = "company_id es obligatorio para el administrador de plataforma"
MSG_SIN_REPORTS = "Tu cuenta no tiene acceso al módulo 'reports'. Contacta con el administrador."
MSG_RANGO = "start_date no puede ser posterior a end_date"
ENDPOINTS = ("list", "summary", "reports", "billing", "daily")


def _subscribe(db, company, code_name: str) -> None:
    """Suscribe la empresa a un modulo activo (mismo patron que test_reports_module.py)."""
    module = db.query(models.AppModule).filter(models.AppModule.code_name == code_name).first()
    if module is None:
        module = models.AppModule(code_name=code_name, name=code_name, is_active=True)
        db.add(module)
        db.commit()
        db.refresh(module)
    db.add(
        models.ModuleSubscription(
            module_id=module.id, company_id=company.id, status=models.SubscriptionStatus.active, expires_at=None
        )
    )
    db.commit()


def _setup(db, *, con_modulos: bool = False):
    company = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    other_worker = make_user(db)
    make_member(db, other_worker, company, role="worker")
    logs = [make_work_log(db, worker, company, start_date=DAY) for _ in range(2)]
    logs.append(make_work_log(db, other_worker, company, start_date=DAY))
    if con_modulos:
        _subscribe(db, company, "reports")
        _subscribe(db, company, "worker_daily_report")
    return SimpleNamespace(company=company, manager=manager, worker=worker, other_worker=other_worker, logs=logs)


def _request(client, nombre: str, company_id, **extra):
    """Llama al endpoint `nombre` de lectura de turnos con parametros de rango validos."""
    if nombre == "list":
        return client.get("/v2/work-logs", params={"company_id": str(company_id), **extra})
    if nombre == "summary":
        return client.get("/v2/work-logs/summary", params={"company_id": str(company_id), **RANGO, **extra})
    if nombre == "reports":
        return client.get("/v2/work-logs/reports", params={"company_id": str(company_id), **RANGO, **extra})
    if nombre == "billing":
        return client.get("/v2/work-logs/billing-summary", params={"company_id": str(company_id), **RANGO})
    return client.get(f"/v2/companies/{company_id}/daily-report", params={"date": DAY.isoformat(), **extra})


def test_list_total_count_no_depende_de_skip_ni_limit(client, db):
    # R-TUR-26 (#232): X-Total-Count es el total de turnos que cumplen los filtros, sin paginar
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(datos.company.id), "limit": 2, "skip": 0})

    assert resp.status_code == 200, resp.text
    assert resp.headers["X-Total-Count"] == "3"
    assert len(resp.json()) == 2


def test_list_limit_mayor_que_2000_es_422(client, db):
    # R-TUR-24 (#232): limit tiene como maximo 2000
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(datos.company.id), "limit": 2001})

    assert resp.status_code == 422, resp.text


def test_worker_con_user_id_ajeno_es_403(client, db):
    # R-ACC-61 (#232): un worker no puede pedir los turnos de otro usuario de su empresa
    datos = _setup(db)
    as_user(client, datos.worker, datos.company, claims=WORKER_CLAIMS)

    resp = client.get(
        "/v2/work-logs",
        params={"company_id": str(datos.company.id), "user_id": str(datos.other_worker.id)},
    )

    assert resp.status_code == 403, resp.text


@pytest.mark.parametrize("nombre", ENDPOINTS)
def test_manager_de_otra_empresa_y_no_miembro_reciben_la_misma_respuesta(client, db, nombre):
    # R-ACC-61 (#232): un manager ajeno y un no miembro obtienen el mismo status y detail
    datos = _setup(db, con_modulos=True)
    otra = make_company(db)
    manager_ajeno = make_user(db)
    make_member(db, manager_ajeno, otra, role="manager")
    no_miembro = make_user(db)

    as_user(client, manager_ajeno, datos.company, claims=MANAGER_CLAIMS)
    resp_ajeno = _request(client, nombre, datos.company.id)
    as_user(client, no_miembro, datos.company, claims=MANAGER_CLAIMS)
    resp_no_miembro = _request(client, nombre, datos.company.id)

    assert resp_ajeno.status_code == 403, resp_ajeno.text
    assert resp_no_miembro.status_code == resp_ajeno.status_code
    assert resp_no_miembro.json()["detail"] == resp_ajeno.json()["detail"] == MSG_NO_ACCESS


def test_pa_sin_company_id_en_summary_es_422(client, db):
    # Aplicacion (#232): el administrador de plataforma debe indicar empresa en el resumen
    pa = make_user(db, role="admin")
    as_user(client, pa, None, claims=PA_CLAIMS)

    resp = client.get("/v2/work-logs/summary", params=RANGO)

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == MSG_PA_SIN_EMPRESA


def test_pa_sin_company_id_en_reports_es_422(client, db):
    # Aplicacion (#232): el administrador de plataforma debe indicar empresa en el informe
    pa = make_user(db, role="admin")
    as_user(client, pa, None, claims=PA_CLAIMS)

    resp = client.get("/v2/work-logs/reports", params=RANGO)

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == MSG_PA_SIN_EMPRESA


def test_reports_sin_modulo_reports_es_403(client, db):
    # R-MOD-15 (#232): el informe exige el modulo 'reports' suscrito por la empresa
    datos = _setup(db, con_modulos=False)
    as_user(client, datos.worker, datos.company, claims=WORKER_CLAIMS)

    resp = client.get("/v2/work-logs/reports", params={"company_id": str(datos.company.id), **RANGO})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SIN_REPORTS


def test_reports_con_modulo_devuelve_items_total_y_summary_en_snake_case(client, db):
    # R-MOD-15 (#232): el informe con modulo devuelve items, total y summary; claves en snake_case
    datos = _setup(db, con_modulos=True)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = client.get(
        "/v2/work-logs/reports", params={"company_id": str(datos.company.id), **RANGO, "include_logs": True}
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 3
    assert len(body["items"]) == 3
    assert "by_user" in body["summary"]
    assert "byUser" not in body["summary"]


def test_summary_devuelve_claves_snake_case(client, db):
    # Aplicacion (#232): el resumen v2 usa claves snake_case
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = _request(client, "summary", datos.company.id)

    assert resp.status_code == 200, resp.text
    assert "by_user" in resp.json()
    assert resp.json()["totals"]["logs_count"] == 3


def test_summary_con_inicio_posterior_al_fin_es_422(client, db):
    # Aplicacion (#232): el rango de fechas debe ser coherente
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = client.get(
        "/v2/work-logs/summary",
        params={"company_id": str(datos.company.id), "start_date": "2026-06-30", "end_date": "2026-06-01"},
    )

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == MSG_RANGO


def test_billing_summary_con_worker_es_403(client, db):
    # Aplicacion (#232): el resumen de facturacion requiere rol manager o superior
    datos = _setup(db)
    as_user(client, datos.worker, datos.company, claims=WORKER_CLAIMS)

    resp = _request(client, "billing", datos.company.id)

    assert resp.status_code == 403, resp.text


def test_daily_report_worker_no_recibe_claves_de_importe(client, db):
    # R-ACC-24 / P-14 (#232): el worker no recibe ninguna clave que contenga "amount" en el parte diario
    datos = _setup(db, con_modulos=True)
    as_user(client, datos.worker, datos.company, claims=WORKER_CLAIMS)

    resp = _request(client, "daily", datos.company.id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["logs"], resp.text
    assert "amount" not in resp.text
    for log in resp.json()["logs"]:
        assert not [clave for clave in log if "amount" in clave or "net" in clave or "gross" in clave]


def test_daily_report_manager_recibe_net_y_gross(client, db):
    # R-ACC-24 / P-14 (#232): el manager recibe net_amount y gross_amount en cada turno del parte
    datos = _setup(db, con_modulos=True)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = _request(client, "daily", datos.company.id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["logs"], resp.text
    for log in resp.json()["logs"]:
        assert "net_amount" in log
        assert "gross_amount" in log
