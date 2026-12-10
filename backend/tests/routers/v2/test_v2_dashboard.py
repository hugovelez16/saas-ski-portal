"""
Dashboard del manager en la API v2 (#233): GET /v2/companies/{company_id}/dashboard-summary.

Guardia de manager (R-ACC-61: otra empresa y no miembro reciben la misma respuesta), empresa suspendida
(R-EMP-24), aislamiento entre empresas, Redis caido sin romper y claves snake_case como schemas.Dashboard*.
"""

from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

DAY = date(2026, 6, 10)
RANGO = {"start_date": "2026-06-01", "end_date": "2026-06-30"}
PA_CLAIMS = {"is_admin": True}
MANAGER_CLAIMS = {"role": "manager"}
WORKER_CLAIMS = {"role": "worker"}
MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_SUSPENDED = "Empresa inactiva o suspendida"
CLAVES_RESUMEN = {
    "company_id",
    "company_name",
    "start_date",
    "end_date",
    "period_metrics",
    "today_metrics",
    "type_breakdown",
    "daily_breakdown",
    "workers_summary",
}
CLAVES_PERIODO = {"total_hours", "total_net", "total_gross", "unique_days", "total_logs", "active_members_count"}
CLAVES_HOY = {"today_hours", "today_logs_count", "today_active_members_count", "today_active_members"}
CLAVES_TRABAJADOR = {
    "user_id",
    "first_name",
    "last_name",
    "email",
    "role",
    "sort_order",
    "is_active",
    "total_hours",
    "total_net",
    "total_gross",
    "unique_days",
    "logs_count",
    "types_breakdown",
}


def _url(company_id) -> str:
    return f"/v2/companies/{company_id}/dashboard-summary"


def _setup(db) -> SimpleNamespace:
    """Empresa con gestor, trabajador y un turno de trabajador en el rango."""
    company = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    make_work_log(db, worker, company, start_date=DAY)
    return SimpleNamespace(company=company, manager=manager, worker=worker)


# R-ACC-61 (#233): manager ajeno y no miembro reciben el mismo 403 y el mismo detail
def test_manager_de_otra_empresa_y_no_miembro_reciben_el_mismo_403(client, db):
    datos = _setup(db)
    otra = make_company(db)
    manager_ajeno = make_user(db)
    make_member(db, manager_ajeno, otra, role="manager")
    no_miembro = make_user(db)

    as_user(client, manager_ajeno, datos.company, claims=MANAGER_CLAIMS)
    resp_ajeno = client.get(_url(datos.company.id), params=RANGO)
    as_user(client, no_miembro, datos.company, claims=MANAGER_CLAIMS)
    resp_no_miembro = client.get(_url(datos.company.id), params=RANGO)

    assert resp_ajeno.status_code == 403, resp_ajeno.text
    assert resp_no_miembro.status_code == resp_ajeno.status_code
    assert resp_ajeno.json()["detail"] == MSG_NO_ACCESS
    assert resp_no_miembro.json()["detail"] == resp_ajeno.json()["detail"]


# R-ACC-61 (#233): un worker de la empresa no accede al dashboard del manager
def test_worker_recibe_403(client, db):
    datos = _setup(db)
    as_user(client, datos.worker, datos.company, claims=WORKER_CLAIMS)

    resp = client.get(_url(datos.company.id), params=RANGO)

    assert resp.status_code == 403, resp.text


# R-EMP-24 (#233): empresa suspendida bloquea al manager
def test_empresa_suspendida_bloquea_al_manager(client, db):
    company = make_company(db, is_active=False)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.get(_url(company.id), params=RANGO)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


# R-EMP-24 (#233): el administrador de plataforma lee la empresa suspendida
def test_empresa_suspendida_sigue_legible_por_el_administrador(client, db):
    company = make_company(db, is_active=False)
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = client.get(_url(company.id), params=RANGO)

    assert resp.status_code == 200, resp.text


# Aplicacion (#233): respuesta 200 en snake_case con la estructura completa de schemas.Dashboard*
def test_respuesta_200_snake_case_con_estructura_completa(client, db):
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)

    resp = client.get(_url(datos.company.id), params=RANGO)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == CLAVES_RESUMEN
    assert body["company_id"] == str(datos.company.id)
    assert set(body["period_metrics"].keys()) == CLAVES_PERIODO
    assert set(body["today_metrics"].keys()) == CLAVES_HOY
    assert body["period_metrics"]["total_logs"] == 1
    assert {fila["user_id"] for fila in body["workers_summary"]} == {
        str(datos.manager.id),
        str(datos.worker.id),
    }
    for fila in body["workers_summary"]:
        assert set(fila.keys()) == CLAVES_TRABAJADOR
    assert "periodMetrics" not in body
    assert "workersSummary" not in body


# Aislamiento (#233): dos empresas no mezclan datos aunque se consulten seguidas (la cache va por empresa)
def test_dos_empresas_no_mezclan_datos(client, db):
    primera = _setup(db)
    segunda = _setup(db)

    as_user(client, primera.manager, primera.company, claims=MANAGER_CLAIMS)
    resp_primera = client.get(_url(primera.company.id), params=RANGO)
    as_user(client, segunda.manager, segunda.company, claims=MANAGER_CLAIMS)
    resp_segunda = client.get(_url(segunda.company.id), params=RANGO)
    as_user(client, primera.manager, primera.company, claims=MANAGER_CLAIMS)
    resp_primera_de_nuevo = client.get(_url(primera.company.id), params=RANGO)

    assert resp_primera.status_code == 200, resp_primera.text
    assert resp_segunda.status_code == 200, resp_segunda.text
    ids_primera = {fila["user_id"] for fila in resp_primera.json()["workers_summary"]}
    ids_segunda = {fila["user_id"] for fila in resp_segunda.json()["workers_summary"]}
    assert ids_primera.isdisjoint(ids_segunda)
    assert resp_primera.json()["company_id"] == str(primera.company.id)
    assert resp_segunda.json()["company_id"] == str(segunda.company.id)
    assert resp_primera_de_nuevo.json() == resp_primera.json()


# Aislamiento y PA (#233): el administrador con empresa inexistente recibe 404 del guard de empresa
# (access_policy.authorize_company, "Empresa no encontrada"), antes de llegar al caso de uso (ValueError -> 400).
def test_pa_con_empresa_inexistente_recibe_404(client, db):
    pa = make_user(db, role="admin")
    as_user(client, pa, None, claims=PA_CLAIMS)

    resp = client.get(_url(uuid4()), params=RANGO)

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Empresa no encontrada"


# T11 (#233): con Redis caido el dashboard responde 200 con la misma forma
def test_redis_caido_no_rompe_el_dashboard(client, db, fake_redis):
    datos = _setup(db)
    as_user(client, datos.manager, datos.company, claims=MANAGER_CLAIMS)
    fake_redis.raise_errors = True

    resp = client.get(_url(datos.company.id), params=RANGO)

    assert resp.status_code == 200, resp.text
    assert set(resp.json().keys()) == CLAVES_RESUMEN


def test_pa_con_empresa_valida_recibe_200(client, db):
    # Aplicacion (#233): el administrador de plataforma con empresa valida accede al resumen
    datos = _setup(db)
    pa = make_user(db, role="admin")
    as_user(client, pa, datos.company, claims=PA_CLAIMS)

    resp = client.get(_url(datos.company.id), params=RANGO)

    assert resp.status_code == 200, resp.text
