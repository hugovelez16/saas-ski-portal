"""Pruebas HTTP de meses activos por empresa en la API v2 (#279).

Rutas: GET /v2/admin/companies/{company_id}/plan-months y
PUT /v2/admin/companies/{company_id}/plan-months/{month} (el mes se normaliza al dia 1).

Reglas: R-MOD-22 (meses activos/inactivos del plan por empresa), R-EMP-45 y R-EMP-49 (lectura y escritura
solo para el PA; manager y worker 403), R-AUD-05 (accion `company.plan_months_changed`), ADR-0004 (aislamiento
multiempresa: `company_id` de la ruta, empresa validada), #279 (el mes se guarda el dia 1), R-ACC-47 (en modo "ver como"
toda escritura responde 403) y R-AUD-01 (cada cambio real deja registro company.plan_months_changed; repetir el
mismo valor no genera entrada). Cuerpos y respuestas en snake_case (ADR-0008).
"""

import uuid
from datetime import date

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
VIEW_AS_MANAGER = {"view_as": "manager"}
AUDIT_ACTION = "company.plan_months_changed"


def _base(company_id) -> str:
    return f"/v2/admin/companies/{company_id}/plan-months"


def _put_url(company_id, month: str) -> str:
    return f"{_base(company_id)}/{month}"


def _seed(db, company, month: date, is_active: bool) -> None:
    db.add(models.CompanyPlanMonth(company_id=company.id, month=month, is_active=is_active))
    db.commit()


@pytest.fixture
def world(db):
    """Empresa con manager y worker, empresa ajena con su propio manager y un PA que no es miembro."""
    company = make_company(db, name="Escuela Norte")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    pa = make_user(db, role="admin")

    other = make_company(db, name="Escuela Sur")
    other_manager = make_user(db)
    make_member(db, other_manager, other, role="manager")

    return {
        "company": company,
        "manager": manager,
        "worker": worker,
        "pa": pa,
        "other": other,
        "other_manager": other_manager,
    }


def _audit_rows(db, company_id):
    db.expire_all()
    return (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == AUDIT_ACTION, models.AuditLog.company_id == company_id)
        .all()
    )


# --- GET (#279) ---


def test_pa_lee_los_meses_ordenados_por_mes_asc(client, db, world):
    """#279: el PA recibe 200 con la lista de meses de la empresa ordenada por month asc."""
    company = world["company"]
    _seed(db, company, date(2027, 1, 1), True)
    _seed(db, company, date(2026, 11, 1), False)
    _seed(db, company, date(2026, 12, 1), True)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [item["month"] for item in body] == ["2026-11-01", "2026-12-01", "2027-01-01"]
    assert [item["is_active"] for item in body] == [False, True, True]
    for item in body:
        assert set(item) == {"month", "is_active", "updated_at"}
        assert isinstance(item["updated_at"], str)


def test_pa_lee_empresa_sin_meses_devuelve_lista_vacia(client, world):
    """#279: una empresa sin meses configurados devuelve 200 con lista vacia."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id))

    assert resp.status_code == 200, resp.text
    assert resp.json() == []


def test_lectura_no_devuelve_meses_de_otra_empresa(client, db, world):
    """#279, aislamiento multiempresa: la lectura de una empresa no muestra los meses de otra."""
    company = world["company"]
    other = world["other"]
    _seed(db, company, date(2026, 12, 1), True)
    _seed(db, other, date(2026, 12, 1), False)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    assert [item["month"] for item in resp.json()] == ["2026-12-01"]
    assert [item["is_active"] for item in resp.json()] == [True]


@pytest.mark.parametrize("actor", ["manager", "worker"], ids=["manager_propia_empresa", "worker"])
def test_lectura_forbidden_para_manager_y_worker_es_403(client, world, actor):
    """#279: solo el PA lee los meses de plan; el manager (incluso de la propia empresa) y el worker reciben 403."""
    company = world["company"]
    user = world[actor]
    as_user(client, user, company)

    resp = client.get(_base(company.id))

    assert resp.status_code == 403, resp.text


def test_lectura_sin_sesion_es_401(client, world):
    """#279: sin sesion la lectura responde 401."""
    client.cookies.clear()

    resp = client.get(_base(world["company"].id))

    assert resp.status_code == 401, resp.text


def test_lectura_empresa_inexistente_es_404(client, world):
    """#279: el PA que lee los meses de una empresa inexistente recibe 404."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(uuid.uuid4()))

    assert resp.status_code == 404, resp.text
    assert "Empresa no encontrada" in resp.json()["detail"]


# --- PUT (#279) ---


def test_pa_escribe_el_mes_y_responde_200_con_el_item(client, db, world):
    """#279: el PA marca un mes y recibe 200 con el item guardado (month en YYYY-MM-01)."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(company.id, "2026-05-01"), json={"is_active": False})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["month"] == "2026-05-01"
    assert body["is_active"] is False
    assert isinstance(body["updated_at"], str)
    db.expire_all()
    row = db.query(models.CompanyPlanMonth).filter_by(company_id=company.id, month=date(2026, 5, 1)).one()
    assert row.is_active is False


def test_put_con_dia_distinto_de_1_normaliza_al_dia_1(client, db, world):
    """#279: un mes enviado con cualquier dia se normaliza al dia 1 de su mes."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(company.id, "2026-05-17"), json={"is_active": True})

    assert resp.status_code == 200, resp.text
    assert resp.json()["month"] == "2026-05-01"
    db.expire_all()
    assert db.query(models.CompanyPlanMonth).filter_by(company_id=company.id, month=date(2026, 5, 1)).count() == 1


def test_put_con_fecha_invalida_es_422(client, world):
    """#279: un mes que no es una fecha valida responde 422."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(company.id, "2026-13-45"), json={"is_active": True})

    assert resp.status_code == 422, resp.text


def test_put_sin_is_active_es_422(client, world):
    """#279: el cuerpo exige is_active booleano."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(company.id, "2026-05-01"), json={})

    assert resp.status_code == 422, resp.text


def test_put_empresa_inexistente_es_404(client, world):
    """#279: marcar un mes de una empresa inexistente responde 404."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(uuid.uuid4(), "2026-05-01"), json={"is_active": True})

    assert resp.status_code == 404, resp.text
    assert "Empresa no encontrada" in resp.json()["detail"]


@pytest.mark.parametrize("actor", ["manager", "worker"], ids=["manager_propia_empresa", "worker"])
def test_escritura_forbidden_para_manager_y_worker_es_403_y_no_guarda(client, db, world, actor):
    """#279: solo el PA escribe los meses; el manager (incluso de la propia empresa) y el worker reciben 403."""
    company = world["company"]
    as_user(client, world[actor], company)

    resp = client.put(_put_url(company.id, "2026-05-01"), json={"is_active": False})

    assert resp.status_code == 403, resp.text
    db.expire_all()
    assert db.query(models.CompanyPlanMonth).filter_by(company_id=company.id).count() == 0


def test_escritura_sin_sesion_es_401(client, db, world):
    """#279: sin sesion la escritura responde 401 y no guarda nada."""
    company = world["company"]
    client.cookies.clear()

    resp = client.put(_put_url(company.id, "2026-05-01"), json={"is_active": False})

    assert resp.status_code == 401, resp.text
    db.expire_all()
    assert db.query(models.CompanyPlanMonth).filter_by(company_id=company.id).count() == 0


def test_escritura_en_ver_como_es_403_y_no_guarda(client, db, world):
    """R-ACC-47, #279: en modo "ver como" (solo lectura) la escritura responde 403 y no guarda ni audita."""
    company = world["company"]
    as_user(client, world["pa"], company, claims=VIEW_AS_MANAGER)

    resp = client.put(_put_url(company.id, "2026-05-01"), json={"is_active": False})

    assert resp.status_code == 403, resp.text
    db.expire_all()
    assert db.query(models.CompanyPlanMonth).filter_by(company_id=company.id).count() == 0
    assert _audit_rows(db, company.id) == []


def test_escritura_deja_auditoria_con_old_y_new(client, db, world):
    """R-AUD-01, #279: un cambio real deja una fila company.plan_months_changed con old_value y new_value."""
    company = world["company"]
    _seed(db, company, date(2026, 7, 1), True)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_put_url(company.id, "2026-07-01"), json={"is_active": False})

    assert resp.status_code == 200, resp.text
    rows = _audit_rows(db, company.id)
    assert len(rows) == 1
    assert rows[0].old_value == {"month": "2026-07-01", "is_active": True}
    assert rows[0].new_value == {"month": "2026-07-01", "is_active": False}
    assert rows[0].actor_user_id == world["pa"].id


def test_repetir_el_mismo_valor_no_crea_segunda_auditoria(client, db, world):
    """R-AUD-01, #279: repetir el mismo valor responde 200 pero no deja una segunda entrada de auditoria."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    first = client.put(_put_url(company.id, "2026-08-01"), json={"is_active": False})
    second = client.put(_put_url(company.id, "2026-08-01"), json={"is_active": False})

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert len(_audit_rows(db, company.id)) == 1
