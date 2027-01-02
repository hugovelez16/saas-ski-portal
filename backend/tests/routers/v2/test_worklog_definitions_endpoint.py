"""
Pruebas HTTP de la edicion de tipos de turno por el worker unico de una empresa autonoma (#466).

Cubre PUT /v2/companies/{id}/worklog-definitions (endpoint nuevo), GET .../worklog-definitions/usage,
PUT /v2/companies/{id}/settings (sin cambios) y el campo has_single_active_member de las vistas de empresa.

No se mockea la logica: se usan el TestClient (`client`), la sesion `db` y las fabricas de tests/factories.py.
"""

from types import SimpleNamespace

import models
import pytest
from audit import AuditAction

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

BASE = "/v2/companies"

MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_SUSPENDED = "Empresa inactiva o suspendida"
MSG_SWITCH_COMPANY = "Cambia a esta empresa para gestionarla"
MSG_IMPERSONATION_READONLY = "Modo suplantacion de solo lectura: sal de la suplantacion para modificar datos"
MSG_MANAGED_DEFINITIONS_READONLY = "En empresas gestionadas solo el equipo gestor puede modificar los tipos de turno"
MSG_DEFINITIONS_SHARED_COMPANY = "Solo puedes modificar los tipos de turno si eres el unico miembro activo de la empresa"

DEFINITIONS = {"particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True}}
NEW_DEFINITIONS = {
    # R-TAR-17: la respuesta devuelve las options como objetos {name, per_unit}
    "particular": {
        "unit": "hours",
        "label": "Particular",
        "options": [{"name": "plus_nocturno", "per_unit": True}],
        "is_active": True,
    },
    "evento": {"unit": "fixed", "label": "Evento", "options": [], "is_active": True},
}
TWO_TYPES = {
    "particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True},
    "evento": {"unit": "fixed", "label": "Evento", "options": [], "is_active": True},
}

EXTRA_FIELDS = [
    {"tax_config": {"social_security": 0.1}},
    {"settings": {"default_is_gross": True}},
    {"is_active": False},
    {"is_managed": True},
    {"platform_settings": {"plan": "pro"}},
    {"name": "Otro Nombre"},
]
INVALID_BODIES = [{}, {"worklog_definitions": None}]


# --- Fixtures y helpers ---


@pytest.fixture
def autonomous(db):
    """Empresa autonoma (is_managed=False) con un unico miembro activo: el worker."""
    company = make_company(db, name="Autonoma Sierra", worklog_definitions=DEFINITIONS, settings={})
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    return SimpleNamespace(company=company, worker=worker)


@pytest.fixture
def managed(db):
    """Empresa gestionada con manager y worker activos. Incluye un platform admin."""
    company = make_company(
        db, name="Escuela Norte", is_managed=True, worklog_definitions=DEFINITIONS, settings={}
    )
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    pa = make_user(db, role="admin")
    return SimpleNamespace(company=company, manager=manager, worker=worker, pa=pa)


def _url(company_id):
    return f"{BASE}/{company_id}/worklog-definitions"


def _usage_url(company_id):
    return f"{BASE}/{company_id}/worklog-definitions/usage"


def _fresh(db, company_id):
    db.expire_all()
    return db.get(models.Company, company_id)


def _fresh_definitions(db, company_id):
    return _fresh(db, company_id).worklog_definitions


def _definition_audit_rows(db, company_id):
    db.expire_all()
    return (
        db.query(models.AuditLog)
        .filter(
            models.AuditLog.action == AuditAction.COMPANY_DEFINITIONS_CHANGED,
            models.AuditLog.company_id == company_id,
        )
        .all()
    )


def _audit_count(db):
    db.expire_all()
    return db.query(models.AuditLog).count()


# --- 1. Worker unico de empresa autonoma: escritura ---


def test_sole_active_worker_adds_option_and_type_in_autonomous_company(client, db, autonomous):
    # #466 (worker unico de empresa autonoma): puede anadir un plus y un tipo nuevo.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"worklog_definitions": NEW_DEFINITIONS}
    assert _fresh_definitions(db, cid) == NEW_DEFINITIONS
    rows = _definition_audit_rows(db, cid)
    assert len(rows) == 1
    assert rows[0].actor_user_id == autonomous.worker.id
    assert rows[0].old_value == {"worklog_definitions": DEFINITIONS}
    assert rows[0].new_value == {"worklog_definitions": NEW_DEFINITIONS}


def test_inactive_membership_of_other_user_does_not_count_as_shared(client, db, autonomous):
    # #466: solo cuentan los miembros activos; una membresia inactiva no convierte la empresa en compartida.
    cid = autonomous.company.id
    make_member(db, make_user(db), autonomous.company, role="worker", is_active=False)
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"worklog_definitions": NEW_DEFINITIONS}
    assert _fresh_definitions(db, cid) == NEW_DEFINITIONS


# --- 2. Worker sin permiso: 403 con mensaje y sin cambios ---


def test_worker_in_managed_company_cannot_edit_worklog_definitions(client, db, managed):
    # #466: en empresa gestionada el worker recibe 403 y nada cambia.
    cid = managed.company.id
    as_user(client, managed.worker, managed.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_MANAGED_DEFINITIONS_READONLY
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


def test_worker_in_autonomous_company_with_two_active_members_is_forbidden(client, db, autonomous):
    # #466: empresa autonoma con dos miembros activos: el worker no edita tipos de turno.
    cid = autonomous.company.id
    make_member(db, make_user(db), autonomous.company, role="worker")
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_DEFINITIONS_SHARED_COMPANY
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


def test_worker_without_membership_in_company_gets_no_access(client, db, autonomous):
    # Acceso por membresia (access_policy.authorize_company): sin membresia activa, 403 NO_ACCESS.
    foreign = make_company(db, name="Escuela Sur", worklog_definitions=DEFINITIONS, settings={})
    make_member(db, make_user(db), foreign, role="manager")
    as_user(client, autonomous.worker, foreign)

    resp = client.put(_url(foreign.id), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS
    assert _fresh_definitions(db, foreign.id) == DEFINITIONS
    assert _definition_audit_rows(db, foreign.id) == []


def test_worker_with_memberships_in_two_companies_must_switch_to_target(client, db, autonomous):
    # Cambio de empresa activa (access_policy.authorize_company): el token de otra empresa suya no basta.
    cid = autonomous.company.id
    other = make_company(db, name="Escuela Sur", worklog_definitions=DEFINITIONS, settings={})
    make_member(db, autonomous.worker, other, role="worker")
    as_user(client, autonomous.worker, other)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


def test_worker_with_token_without_active_company_must_switch_to_target(client, db, autonomous):
    # R-ACC-72: el permiso es sobre la empresa activa; un token sin empresa tampoco basta.
    cid = autonomous.company.id
    as_user(client, autonomous.worker)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


def test_worker_in_suspended_autonomous_company_is_forbidden(client, db):
    # Empresa inactiva o suspendida (access_policy.authorize_company): 403 aunque sea el unico miembro.
    company = make_company(
        db, name="Autonoma Suspendida", is_active=False, worklog_definitions=DEFINITIONS, settings={}
    )
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    as_user(client, worker, company)

    resp = client.put(_url(company.id), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED
    assert _fresh_definitions(db, company.id) == DEFINITIONS
    assert _definition_audit_rows(db, company.id) == []


# --- 3. Manager y platform admin ---


def test_manager_of_managed_company_with_several_members_can_edit(client, db, managed):
    # R-EMP-08 y R-ACC-72 (manager edita tipos de turno de su empresa).
    cid = managed.company.id
    as_user(client, managed.manager, managed.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"worklog_definitions": NEW_DEFINITIONS}
    assert _fresh_definitions(db, cid) == NEW_DEFINITIONS
    rows = _definition_audit_rows(db, cid)
    assert len(rows) == 1
    assert rows[0].actor_user_id == managed.manager.id


def test_platform_admin_can_edit_worklog_definitions(client, db, managed):
    # #466 (platform admin): permitido siempre.
    cid = managed.company.id
    as_user(client, managed.pa, managed.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"worklog_definitions": NEW_DEFINITIONS}
    assert _fresh_definitions(db, cid) == NEW_DEFINITIONS


def test_impersonated_manager_gets_read_only_403(client, db, managed):
    # R-ACC-66: suplantacion de solo lectura (access_policy.assert_impersonation_read_only): no se escribe.
    cid = managed.company.id
    as_user(
        client, managed.manager, managed.company, scope="impersonated", claims={"admin_user_id": str(managed.pa.id)}
    )

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_IMPERSONATION_READONLY
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


# --- 4. Validacion del cuerpo (422) ---


@pytest.mark.parametrize("extra", EXTRA_FIELDS, ids=lambda extra: next(iter(extra)))
def test_extra_fields_next_to_valid_definitions_are_rejected_422(client, db, autonomous, extra):
    # R-ACC-73: el cuerpo del PUT es estricto; campos de plataforma o de empresa no se aceptan.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json={"worklog_definitions": NEW_DEFINITIONS, **extra})

    assert resp.status_code == 422, resp.text
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


@pytest.mark.parametrize("body", INVALID_BODIES, ids=["empty_body", "null_definitions"])
def test_missing_or_null_definitions_is_rejected_422(client, db, autonomous, body):
    # R-ACC-73: worklog_definitions es obligatorio y no admite null.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json=body)

    assert resp.status_code == 422, resp.text
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


# --- 5. Borrado de tipos: 409 con turnos, 200 sin turnos (limpia tarifa del miembro) ---


def test_removing_type_with_work_logs_is_blocked_with_409_and_kept(client, db, autonomous):
    # R-EMP-41 (borrado seguro de tipos de turno): un tipo con turnos no se borra.
    cid = autonomous.company.id
    company = _fresh(db, cid)
    company.worklog_definitions = TWO_TYPES
    db.commit()
    make_work_log(db, autonomous.worker, company, type="evento", net_amount=100.0)
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(
        _url(cid), json={"worklog_definitions": {"particular": TWO_TYPES["particular"]}}
    )

    assert resp.status_code == 409, resp.text
    assert set(_fresh_definitions(db, cid)) == {"particular", "evento"}
    assert _definition_audit_rows(db, cid) == []


def test_removing_type_without_work_logs_succeeds_and_cleans_member_rate(client, db, autonomous):
    # R-EMP-41 (borrado seguro de tipos de turno): sin turnos se borra y se limpia la tarifa del miembro.
    cid = autonomous.company.id
    company = _fresh(db, cid)
    company.worklog_definitions = TWO_TYPES
    member = db.query(models.CompanyMember).filter_by(user_id=autonomous.worker.id, company_id=cid).one()
    member.rates_config = {
        "particular": {"base_rate": 30.0, "tax_overrides": {}},
        "evento": {"base_rate": 100.0, "is_gross": True, "tax_overrides": {}},
    }
    db.commit()
    kept = {"particular": TWO_TYPES["particular"]}
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(_url(cid), json={"worklog_definitions": kept})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"worklog_definitions": kept}
    assert _fresh_definitions(db, cid) == kept
    db.expire_all()
    refreshed = db.query(models.CompanyMember).filter_by(user_id=autonomous.worker.id, company_id=cid).one()
    assert "evento" not in refreshed.rates_config
    assert "particular" in refreshed.rates_config
    rows = _definition_audit_rows(db, cid)
    assert len(rows) == 1
    assert rows[0].actor_user_id == autonomous.worker.id


# --- 6. Uso de tipos (GET .../usage) ---


def test_usage_is_readable_by_sole_active_worker_of_autonomous_company(client, db, autonomous):
    # #466: el worker unico puede consultar el uso de los tipos para decidir que borrar.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.get(_usage_url(cid))

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"particular": {"work_logs_count": 0, "member_rates_count": 1}}


def test_usage_is_forbidden_for_worker_in_managed_company(client, db, managed):
    # #466: en empresa gestionada el uso de tipos sigue siendo solo del equipo gestor.
    cid = managed.company.id
    as_user(client, managed.worker, managed.company)

    resp = client.get(_usage_url(cid))

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_MANAGED_DEFINITIONS_READONLY


def test_usage_is_forbidden_for_worker_with_two_active_members(client, db, autonomous):
    # #466: empresa autonoma compartida: el worker no consulta el uso de tipos.
    cid = autonomous.company.id
    make_member(db, make_user(db), autonomous.company, role="worker")
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.get(_usage_url(cid))

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_DEFINITIONS_SHARED_COMPANY


# --- 7. Ajustes de manager: el worker unico sigue sin acceso ---


def test_sole_worker_of_autonomous_company_still_gets_403_on_settings_put(client, db, autonomous):
    # R-ACC-72 (endpoint de ajustes solo para manager): el permiso nuevo no se extiende a /settings.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.put(
        f"{BASE}/{cid}/settings", json={"worklog_definitions": NEW_DEFINITIONS}
    )

    assert resp.status_code == 403, resp.text
    assert _fresh_definitions(db, cid) == DEFINITIONS
    assert _definition_audit_rows(db, cid) == []


# --- 8. Campo has_single_active_member en las vistas de empresa ---


def test_reduced_view_flags_sole_active_worker_as_true(client, db, autonomous):
    # #466 (D): worker unico de empresa autonoma -> has_single_active_member true.
    cid = autonomous.company.id
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is True


def test_reduced_view_flags_shared_autonomous_company_as_false(client, db, autonomous):
    # #466 (D): dos miembros activos -> has_single_active_member false.
    cid = autonomous.company.id
    make_member(db, make_user(db), autonomous.company, role="worker")
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is False


def test_reduced_view_ignores_inactive_members_in_flag(client, db, autonomous):
    # #466 (D): una membresia inactiva no cuenta para has_single_active_member.
    cid = autonomous.company.id
    make_member(db, make_user(db), autonomous.company, role="worker", is_active=False)
    as_user(client, autonomous.worker, autonomous.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is True


def test_reduced_view_flag_is_null_for_worker_in_managed_company(client, db, managed):
    # #466 (D): empresa gestionada -> has_single_active_member null.
    cid = managed.company.id
    as_user(client, managed.worker, managed.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is None


def test_reduced_view_flag_is_null_for_manager(client, db, managed):
    # #466 (D): manager -> has_single_active_member null, tambien en empresa gestionada.
    cid = managed.company.id
    as_user(client, managed.manager, managed.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is None


def test_reduced_view_flag_is_null_for_manager_of_autonomous_company(client, db, autonomous):
    # #466 (D): manager de empresa autonoma -> has_single_active_member null.
    cid = autonomous.company.id
    manager = make_user(db)
    make_member(db, manager, autonomous.company, role="manager")
    as_user(client, manager, autonomous.company)

    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["has_single_active_member"] is None


def test_user_companies_view_of_manager_has_null_flag(client, db, managed):
    # #466 (D): /v2/users/{id}/companies (vista reducida del manager) -> has_single_active_member null.
    cid = managed.company.id
    as_user(client, managed.manager, managed.company)

    resp = client.get(f"/v2/users/{managed.manager.id}/companies")

    assert resp.status_code == 200, resp.text
    items = [item for item in resp.json() if item["id"] == str(cid)]
    assert len(items) == 1
    assert items[0]["has_single_active_member"] is None


def test_audit_is_not_written_by_rejected_writes(client, db, autonomous):
    # #466: un rechazo (422) no deja auditoria, ni siquiera parcial.
    as_user(client, autonomous.worker, autonomous.company)
    before = _audit_count(db)

    resp = client.put(_url(autonomous.company.id), json={"worklog_definitions": NEW_DEFINITIONS, "name": "X"})

    assert resp.status_code == 422, resp.text
    assert _audit_count(db) == before
