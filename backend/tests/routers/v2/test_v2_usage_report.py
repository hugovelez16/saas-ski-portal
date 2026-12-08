"""Pruebas HTTP del panel de consumo y del informe de uso (#281).

Rutas: GET /v2/companies/{company_id}/usage (panel de la empresa, manager o PA) y
GET /v2/admin/usage-report?month=YYYY-MM (informe de todas las escuelas, solo PA).

Reglas: R-MOD-22 (plan por empresa), R-MOD-23 (pico mensual por rol; mes pasado sin fila = null),
R-MOD-26 (importes de los planes comerciales), R-ACC-61 (manager ajeno y worker reciben 403), R-EMP-45 y
R-EMP-49 (informe solo para el PA), ADR-0004 (aislamiento multiempresa: company_id de la ruta).
Respuestas en snake_case (ADR-0008).
"""

from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
PAST_MONTH = "2025-03"
PAST_MONTH_DATE = date(2025, 3, 1)
PANEL_KEYS = {
    "month",
    "plan",
    "plan_kind",
    "monthly_fee",
    "included_monitors",
    "included_managers",
    "peak_monitors",
    "peak_managers",
    "extra_monitors",
    "extra_managers",
    "extra_cost",
    "estimated_total",
}
REPORT_URL = "/v2/admin/usage-report"


def _current_month() -> date:
    """Mes natural en Europe/Madrid, dia 1 (criterio de R-MOD-23)."""
    return datetime.now(ZoneInfo("Europe/Madrid")).date().replace(day=1)


def _panel_url(company_id) -> str:
    return f"/v2/companies/{company_id}/usage"


def _company(db, name: str, plan: str | None = None):
    settings = {"_platform": {"plan": plan}} if plan is not None else None
    return make_company(db, name=name, settings=settings)


def _set_peak(db, company, month: date, monitors: int, managers: int) -> None:
    db.add(
        models.CompanyMonthlyUsage(company_id=company.id, month=month, peak_monitors=monitors, peak_managers=managers)
    )
    db.commit()


def _set_plan_month(db, company, month: date, is_active: bool) -> None:
    db.add(models.CompanyPlanMonth(company_id=company.id, month=month, is_active=is_active))
    db.commit()


@pytest.fixture
def world(db):
    """Escuela con manager y worker (plan Pista Verde), escuela ajena con su manager y un PA."""
    company = _company(db, "Escuela Norte", plan="pista_verde")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    other = _company(db, "Escuela Sur")
    other_manager = make_user(db)
    make_member(db, other_manager, other, role="manager")
    pa = make_user(db, role="admin")
    return SimpleNamespace(
        company=company, manager=manager, worker=worker, other=other, other_manager=other_manager, pa=pa
    )


# --- Panel de la empresa: GET /v2/companies/{company_id}/usage (R-MOD-22, R-MOD-23, R-MOD-26) ---


def test_manager_obtiene_el_panel_de_su_empresa_con_extras_e_importe(client, db, world):
    """#281 (R-MOD-26): Pista Verde con pico 12/1 da 2 adicionales de monitor y total 147."""
    company = world.company
    _set_peak(db, company, _current_month(), monitors=12, managers=1)
    as_user(client, world.manager, company)

    resp = client.get(_panel_url(company.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["month"] == _current_month().isoformat()
    assert body["plan"] == "pista_verde"
    assert body["plan_kind"] == "commercial"
    assert (body["monthly_fee"], body["included_monitors"], body["included_managers"]) == (129, 10, 1)
    assert (body["peak_monitors"], body["peak_managers"]) == (12, 1)
    assert (body["extra_monitors"], body["extra_managers"]) == (2, 0)
    assert body["extra_cost"] == 18
    assert body["estimated_total"] == 147


def test_panel_tiene_exactamente_las_claves_del_contrato(client, world):
    """#281 (R-MOD-22): el panel no expone limits, modules ni settings; solo los campos del contrato en snake_case."""
    company = world.company
    as_user(client, world.manager, company)

    resp = client.get(_panel_url(company.id))

    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == PANEL_KEYS
    assert not {"limits", "modules", "settings", "platform_settings"} & set(resp.json())


def test_panel_de_empresa_sin_plan_devuelve_plan_kind_none(client, db):
    """#281 (R-MOD-22): sin plan el panel responde 200, plan null, plan_kind none e importes null."""
    company = _company(db, "Escuela Centro")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company)

    resp = client.get(_panel_url(company.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["plan"] is None
    assert body["plan_kind"] == "none"
    assert body["monthly_fee"] is None
    assert body["estimated_total"] is None


def test_pa_obtiene_el_panel_de_cualquier_empresa(client, db, world):
    """#281 (R-MOD-22, R-MOD-26): el PA lee el panel de una empresa de la que no es miembro (Pista Roja: total 399)."""
    roja = _company(db, "Escuela Roja", plan="pista_roja")
    _set_peak(db, roja, _current_month(), monitors=12, managers=1)
    as_user(client, world.pa, roja, claims=PA_CLAIMS)

    resp = client.get(_panel_url(roja.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["plan"] == "pista_roja"
    assert body["extra_monitors"] == 0
    assert body["estimated_total"] == 399


def test_manager_de_otra_empresa_recibe_403_en_el_panel(client, world):
    """R-ACC-61, ADR-0004: el manager de la empresa A no lee el panel de la empresa B."""
    as_user(client, world.manager, world.company)

    resp = client.get(_panel_url(world.other.id))

    assert resp.status_code == 403, resp.text


def test_worker_recibe_403_en_el_panel(client, world):
    """R-ACC-61, #281: el worker de la empresa no ve el panel (requiere manager)."""
    as_user(client, world.worker, world.company)

    resp = client.get(_panel_url(world.company.id))

    assert resp.status_code == 403, resp.text


def test_panel_sin_sesion_es_401(client, world):
    """#281: sin sesion el panel responde 401."""
    client.cookies.clear()

    resp = client.get(_panel_url(world.company.id))

    assert resp.status_code == 401, resp.text


# --- Informe de uso: GET /v2/admin/usage-report (R-MOD-23, R-EMP-45, R-EMP-49) ---


def _report_companies(db) -> SimpleNamespace:
    """Tres escuelas con planes distintos y datos del mes pasado; Centro no tiene plan ni fila."""
    norte = _company(db, "Escuela Norte", plan="pista_verde")
    _set_peak(db, norte, PAST_MONTH_DATE, monitors=12, managers=1)
    _set_plan_month(db, norte, PAST_MONTH_DATE, True)

    sur = _company(db, "Escuela Sur", plan="personalizado")
    _set_peak(db, sur, PAST_MONTH_DATE, monitors=4, managers=2)
    _set_plan_month(db, sur, PAST_MONTH_DATE, False)

    centro = _company(db, "Escuela Centro")
    return SimpleNamespace(norte=norte, sur=sur, centro=centro)


def test_pa_obtiene_el_informe_de_un_mes_con_una_fila_por_escuela(client, db):
    """#281 (R-MOD-23, R-EMP-45): el PA recibe una fila por empresa, ordenada por nombre, con plan, picos y month_active."""
    escuelas = _report_companies(db)
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(REPORT_URL, params={"month": PAST_MONTH})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["month"] == "2025-03-01"
    assert [row["company_name"] for row in body["rows"]] == ["Escuela Centro", "Escuela Norte", "Escuela Sur"]
    rows = {row["company_id"]: row for row in body["rows"]}
    assert set(rows) == {str(escuelas.norte.id), str(escuelas.sur.id), str(escuelas.centro.id)}

    norte = rows[str(escuelas.norte.id)]
    assert norte["plan"] == "pista_verde"
    assert norte["plan_kind"] == "commercial"
    assert norte["month_active"] is True
    assert (norte["peak_monitors"], norte["peak_managers"]) == (12, 1)

    sur = rows[str(escuelas.sur.id)]
    assert sur["plan"] == "personalizado"
    assert sur["plan_kind"] == "custom"
    assert sur["month_active"] is False
    assert (sur["peak_monitors"], sur["peak_managers"]) == (4, 2)

    centro = rows[str(escuelas.centro.id)]
    assert centro["plan"] is None
    assert centro["plan_kind"] == "none"
    assert centro["month_active"] is None


def test_mes_pasado_sin_fila_da_pico_null_en_el_informe(client, db):
    """#281 (R-MOD-23): un mes pasado sin fila de pico responde peak null (nunca 0) en el informe."""
    escuela = _company(db, "Escuela Sin Fila", plan="pista_verde")
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(REPORT_URL, params={"month": PAST_MONTH})

    assert resp.status_code == 200, resp.text
    row = next(r for r in resp.json()["rows"] if r["company_id"] == str(escuela.id))
    assert row["peak_monitors"] is None
    assert row["peak_managers"] is None


def test_informe_del_mes_en_curso_combina_la_fila_con_los_activos(client, db):
    """#281 (R-MOD-23): el informe del mes en curso usa max(fila, miembros activos ahora) por rol."""
    escuela = _company(db, "Escuela Activa", plan="pista_verde")
    manager = make_user(db)
    make_member(db, manager, escuela, role="manager")
    for _ in range(2):
        make_member(db, make_user(db), escuela, role="worker")
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(REPORT_URL)

    assert resp.status_code == 200, resp.text
    assert resp.json()["month"] == _current_month().isoformat()
    row = next(r for r in resp.json()["rows"] if r["company_id"] == str(escuela.id))
    assert (row["peak_monitors"], row["peak_managers"]) == (2, 1)


def test_informe_sin_month_usa_el_mes_en_curso(client, db):
    """#281: sin parametro month el informe responde el mes en curso (dia 1)."""
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(REPORT_URL)

    assert resp.status_code == 200, resp.text
    assert resp.json()["month"] == _current_month().isoformat()


@pytest.mark.parametrize("actor", ["manager", "worker"], ids=["manager", "worker"])
def test_informe_forbidden_para_manager_y_worker_es_403(client, world, actor):
    """R-EMP-45, R-EMP-49, #281: el informe es solo del PA; manager y worker reciben 403."""
    user = world.manager if actor == "manager" else world.worker
    as_user(client, user, world.company)

    resp = client.get(REPORT_URL, params={"month": PAST_MONTH})

    assert resp.status_code == 403, resp.text


def test_informe_sin_sesion_es_401(client):
    """#281: sin sesion el informe responde 401."""
    client.cookies.clear()

    resp = client.get(REPORT_URL, params={"month": PAST_MONTH})

    assert resp.status_code == 401, resp.text


@pytest.mark.parametrize("month", ["2026-13", "abc", "2026-1"], ids=["mes_13", "texto", "sin_cero"])
def test_informe_con_month_mal_formado_es_422(client, db, month):
    """#281: un month que no es YYYY-MM valido responde 422."""
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(REPORT_URL, params={"month": month})

    assert resp.status_code == 422, resp.text
