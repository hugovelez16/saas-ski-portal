"""
Pruebas HTTP de la API v2 de empresa (PR-17.0): /v2/companies, /v2/me/companies y /v2/users/{id}/companies.

Contrato: JSON en snake_case sin alias camelCase; la politica de acceso es identica a v1
(access_policy.py y routers/deps.py). Hoy los endpoints v2 de empresa no existen, asi que estas
pruebas deben FALLAR (404/405 o ausencia de funcionalidad). Cada prueba comprueba primero el codigo
de estado para que el fallo sea siempre por la razon correcta y no por un assert posterior.

No se mockea la logica: se usan el TestClient (`client`), la sesion `db` y las fabricas de tests/factories.py.
"""

import asyncio
import copy
import re
import uuid
from datetime import date, time
from types import SimpleNamespace

import models
import pytest
from access_policy import MSG_VIEW_AS_READONLY
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

from tests.factories import as_user, make_company, make_member, make_token, make_user, make_work_log

BASE = "/v2/companies"
ME_COMPANIES = "/v2/me/companies"

MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_SUSPENDED = "Empresa inactiva o suspendida"
MSG_SWITCH_COMPANY = "Cambia a esta empresa para gestionarla"
MSG_NOT_FOUND = "Empresa no encontrada"
MSG_NO_CHANGES = "No hay cambios que guardar"
MSG_DELETE_BLOCKED = "No se puede borrar la empresa: tiene "

VIEW_AS_WORKER = {"view_as": "worker"}
VIEW_AS_MANAGER = {"view_as": "manager"}

ESCUELA_NORTE = "Escuela Norte"
TAX_CONFIG = {"social_security": 0.0648}
DEFINITIONS = {"particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True}}
SETTINGS = {"default_is_gross": False}

# Claves de estructura del contrato (CompanyFull, CompanyReduced, miembro y usuario del miembro).
FULL_KEYS = {
    "id",
    "name",
    "is_active",
    "is_managed",
    "tax_config",
    "worklog_definitions",
    "settings",
    "platform_settings",
    "created_at",
    "updated_at",
}
# Datos de la membresia del usuario objetivo que anade la vista completa de /v2/users/{id}/companies.
MEMBERSHIP_KEYS = {"role", "is_active_member", "rates_config", "is_gross"}
REDUCED_KEYS = {
    "id",
    "name",
    "is_managed",
    "role",
    "is_active_member",
    "rates_config",
    "is_gross",
    "worklog_definitions",
    "tax_config",
    "has_single_active_member",
}
MEMBER_KEYS = {
    "user_id",
    "company_id",
    "role",
    "is_active",
    "sort_order",
    "rates_config",
    "is_gross",
    "settings",
    "joined_at",
    "user",
}
MEMBER_USER_KEYS = {"id", "email", "first_name", "last_name", "is_active"}
FORBIDDEN_ANYWHERE = ("cost_markup",)

# Actores de la matriz. PA en "ver como" se modela con el claim view_as sobre el token del PA.
NON_PA_ACTORS = ["manager", "worker", "pa_view_as_worker", "pa_view_as_manager"]


# --- Fixtures y helpers ---


@pytest.fixture
def world(db):
    """Empresa con manager y worker, empresa suspendida con los mismos miembros y una empresa ajena
    con su propio manager. El PA no es miembro de ninguna."""
    company = make_company(
        db, name=ESCUELA_NORTE, tax_config=TAX_CONFIG, worklog_definitions=DEFINITIONS, settings=SETTINGS
    )
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    pa = make_user(db, role="admin")

    suspended = make_company(db, name="Escuela Suspendida", is_active=False)
    make_member(db, manager, suspended, role="manager")
    make_member(db, worker, suspended, role="worker")

    other = make_company(db, name="Escuela Sur")
    other_manager = make_user(db)
    make_member(db, other_manager, other, role="manager")

    return SimpleNamespace(
        company=company,
        manager=manager,
        worker=worker,
        pa=pa,
        suspended=suspended,
        other=other,
        other_manager=other_manager,
    )


def _act(client, world, actor: str):
    """Deja en el cliente el token del actor sobre la empresa del escenario."""
    if actor == "manager":
        return as_user(client, world.manager, world.company)
    if actor == "worker":
        return as_user(client, world.worker, world.company)
    if actor == "pa":
        return as_user(client, world.pa, world.company)
    if actor == "pa_view_as_worker":
        return as_user(client, world.pa, world.company, claims=VIEW_AS_WORKER)
    if actor == "pa_view_as_manager":
        return as_user(client, world.pa, world.company, claims=VIEW_AS_MANAGER)
    raise ValueError(f"actor desconocido: {actor}")


def _fresh(db, company_id):
    db.expire_all()
    return db.get(models.Company, company_id)


def _company_count(db):
    db.expire_all()
    return db.query(models.Company).count()


def _audit_rows(db, action=None, company_id=None):
    db.expire_all()
    query = db.query(models.AuditLog)
    if action is not None:
        query = query.filter(models.AuditLog.action == action)
    if company_id is not None:
        query = query.filter(models.AuditLog.company_id == company_id)
    return query.all()


def _audit_count(db):
    db.expire_all()
    return db.query(models.AuditLog).count()


def _all_keys(node):
    """Todas las claves de una estructura JSON anidada, a cualquier profundidad."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _all_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _all_keys(item)


def _assert_snake_case(body):
    """Ninguna clave de estructura contiene mayusculas. Los datos del usuario (tax_config, worklog,
    settings) se crean con claves en minuscula en este fichero, asi que la comprobacion es completa."""
    camel = [key for key in _all_keys(body) if isinstance(key, str) and re.search(r"[A-Z]", key)]
    assert camel == [], f"claves no snake_case: {camel}"


def _assert_no_leak(body):
    keys = set(_all_keys(body))
    leaked = [name for name in FORBIDDEN_ANYWHERE if name in keys]
    assert leaked == [], f"campos que no deben salir: {leaked}"


def _assert_reduced(body, *, role):
    assert set(body) == REDUCED_KEYS, sorted(body)
    assert "is_active" not in body
    assert "settings" not in body
    assert "platform_settings" not in body
    assert body["role"] == role
    _assert_no_leak(body)
    _assert_snake_case(body)


def _assert_full(body):
    assert set(body) == FULL_KEYS, sorted(body)
    _assert_no_leak(body)
    _assert_snake_case(body)


def _assert_full_with_membership(body, *, role, is_active_member=True):
    """Vista completa de `/v2/users/{id}/companies`: CompanyFull mas la membresia del usuario objetivo."""
    assert set(body) == FULL_KEYS | MEMBERSHIP_KEYS, sorted(body)
    assert body["role"] == role
    assert body["is_active_member"] is is_active_member
    assert isinstance(body["rates_config"], dict)
    _assert_no_leak(body)
    _assert_snake_case(body)


def _ids(items):
    return {item["id"] for item in items}


# --- 1. Matriz de permisos: solo el PA actuando gestiona empresas ---


@pytest.mark.parametrize("actor", NON_PA_ACTORS)
def test_list_companies_is_platform_admin_only(client, world, actor):
    _act(client, world, actor)

    resp = client.get(BASE)

    assert resp.status_code == 403, resp.text


@pytest.mark.parametrize("actor", NON_PA_ACTORS)
def test_create_company_is_platform_admin_only(client, db, world, actor):
    _act(client, world, actor)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Nueva Escuela", "tax_config": {}})

    assert resp.status_code == 403, resp.text
    assert _company_count(db) == before


@pytest.mark.parametrize("actor", NON_PA_ACTORS)
def test_update_company_is_platform_admin_only(client, db, world, actor):
    _act(client, world, actor)

    resp = client.put(f"{BASE}/{world.company.id}", json={"name": "Cambiada"})

    assert resp.status_code == 403, resp.text
    assert _fresh(db, world.company.id).name == ESCUELA_NORTE
    assert _audit_rows(db, company_id=world.company.id) == []


@pytest.mark.parametrize("actor", NON_PA_ACTORS)
def test_delete_company_is_platform_admin_only(client, db, world, actor):
    _act(client, world, actor)

    resp = client.delete(f"{BASE}/{world.company.id}")

    assert resp.status_code == 403, resp.text
    assert _fresh(db, world.company.id) is not None


# --- 2. Alta: validacion y auditoria ---


def test_create_company_returns_201_full_view_and_audits_creation(client, db, world):
    as_user(client, world.pa, world.company)

    resp = client.post(BASE, json={"name": "Nueva Escuela", "tax_config": {}})

    assert resp.status_code == 201, resp.text
    body = resp.json()
    _assert_full(body)
    assert body["name"] == "Nueva Escuela"
    assert body["is_active"] is True
    assert body["is_managed"] is False
    assert body["tax_config"] == {}
    rows = _audit_rows(db, "company.created", uuid.UUID(body["id"]))
    assert len(rows) == 1
    assert rows[0].actor_user_id == world.pa.id
    assert rows[0].new_value == {"name": "Nueva Escuela", "is_active": True, "is_managed": False}


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="only_spaces"),
        pytest.param("x" * 121, id="121_chars"),
    ],
)
def test_create_company_rejects_invalid_name_with_422(client, db, world, name):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": name, "tax_config": {}})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


def test_create_company_accepts_name_of_exactly_120_chars(client, world):
    as_user(client, world.pa, world.company)

    resp = client.post(BASE, json={"name": "x" * 120, "tax_config": {}})

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "x" * 120


def test_create_company_strips_surrounding_spaces_from_name(client, world):
    as_user(client, world.pa, world.company)

    resp = client.post(BASE, json={"name": "  Escuela Recortada  ", "tax_config": {}})

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Escuela Recortada"


def test_create_company_requires_tax_config(client, db, world):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Sin impuestos"})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


def test_create_company_accepts_empty_tax_config(client, world):
    as_user(client, world.pa, world.company)

    resp = client.post(BASE, json={"name": "Impuestos vacios", "tax_config": {}})

    assert resp.status_code == 201, resp.text
    assert resp.json()["tax_config"] == {}


@pytest.mark.parametrize(
    "tax_config",
    [
        pytest.param({"iva": -0.1}, id="negative_rate"),
        pytest.param({"iva": 1.5}, id="rate_above_one"),
        pytest.param({"iva": "0.1"}, id="rate_as_string"),
        pytest.param({"": 0.1}, id="empty_tax_name"),
        pytest.param({"x" * 51: 0.1}, id="tax_name_51_chars"),
        pytest.param({f"t{i}": 0.01 for i in range(21)}, id="more_than_20_taxes"),
        pytest.param({"irpf": 0.6, "ss": 0.5}, id="tax_sum_above_one"),
    ],
)
def test_create_company_rejects_invalid_tax_config(client, db, world, tax_config):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Impuestos malos", "tax_config": tax_config})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


@pytest.mark.parametrize("unit", ["days", "fixed"])
def test_create_company_accepts_days_and_fixed_worklog_units(client, world, unit):
    as_user(client, world.pa, world.company)
    definitions = {"guardia": {"unit": unit, "label": "Guardia", "options": [], "is_active": True}}

    resp = client.post(BASE, json={"name": "Turnos", "tax_config": {}, "worklog_definitions": definitions})

    assert resp.status_code == 201, resp.text
    assert resp.json()["worklog_definitions"] == definitions


@pytest.mark.parametrize(
    "definition",
    [
        pytest.param({"unit": "weeks", "label": "G"}, id="unit_weeks"),
        pytest.param({"label": "G"}, id="missing_unit"),
        pytest.param({"unit": "hours", "label": "G", "fields": []}, id="fields_retirado"),
    ],
)
def test_create_company_rejects_invalid_worklog_unit(client, db, world, definition):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Turnos", "tax_config": {}, "worklog_definitions": {"guardia": definition}})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


def test_create_company_rejects_cost_markup_in_settings(client, db, world):
    """CompanySettings tiene extra="forbid": cost_markup no es una clave admitida en escritura."""
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(
        BASE,
        json={"name": "Con coste", "tax_config": {}, "settings": {"cost_markup": 1.2}},
    )

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


def test_create_company_rejects_null_is_active(client, db, world):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Nula", "tax_config": {}, "is_active": None})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


# --- 3. Edicion: auditoria por campo y casos sin cambios ---

# (payload v2, accion de auditoria esperada, campo que cambia)
EVENT_CASES = [
    pytest.param({"tax_config": {"social_security": 0.1}}, "company.tax_config_changed", "tax_config", id="tax_config"),
    pytest.param({"settings": {"default_is_gross": True}}, "company.settings_changed", "settings", id="settings"),
    pytest.param(
        {
            "platform_settings": {
                "plan": "pro",
                "limits": {"max_monitors": 10, "max_managers": 2},
                "modules": {"coordination": True},
            }
        },
        "company.platform_settings_changed",
        "platform_settings",
        id="platform_settings",
    ),
    pytest.param(
        {
            "worklog_definitions": {
                "guardia": {"unit": "hours", "label": "Guardia", "options": [], "is_active": True}
            }
        },
        "company.worklog_definitions_changed",
        "worklog_definitions",
        id="worklog_definitions",
    ),
    pytest.param({"name": "Renombrada"}, "company.updated", "name", id="name"),
    pytest.param({"is_managed": True}, "company.managed_changed", "is_managed", id="is_managed"),
    pytest.param({"is_active": False}, "company.suspended", "is_active", id="suspended"),
]

# Valor antiguo de cada campo en el escenario `world.company`
OLD_VALUES = {
    "tax_config": TAX_CONFIG,
    "settings": SETTINGS,
    "platform_settings": {},
    "worklog_definitions": DEFINITIONS,
    "name": ESCUELA_NORTE,
    "is_managed": False,
    "is_active": True,
}


@pytest.mark.parametrize("payload, action, field", EVENT_CASES)
def test_put_emits_single_event_with_old_and_new_value(client, db, world, payload, action, field):
    cid = world.company.id
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{cid}", json=payload)

    assert resp.status_code == 200, resp.text
    rows = _audit_rows(db, action, cid)
    assert len(rows) == 1
    assert rows[0].actor_user_id == world.pa.id
    assert rows[0].old_value == {field: OLD_VALUES[field]}
    assert rows[0].new_value == {field: payload[field]}
    assert rows[0].reason is None


def test_put_with_several_fields_emits_one_event_per_field(client, db, world):
    cid = world.company.id
    as_user(client, world.pa, world.company)

    resp = client.put(
        f"{BASE}/{cid}",
        json={"name": "Renombrada", "is_managed": True, "tax_config": {"social_security": 0.1}},
    )

    assert resp.status_code == 200, resp.text
    rows = _audit_rows(db, company_id=cid)
    assert {row.action for row in rows} == {
        "company.updated",
        "company.managed_changed",
        "company.tax_config_changed",
    }
    assert len(rows) == 3
    assert all(row.actor_user_id == world.pa.id for row in rows)


def test_suspend_stores_reason_only_on_is_active_event(client, db, world):
    cid = world.company.id
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{cid}", json={"is_active": False, "reason": "Impago", "name": "Renombrada"})

    assert resp.status_code == 200, resp.text
    suspended = _audit_rows(db, "company.suspended", cid)
    updated = _audit_rows(db, "company.updated", cid)
    assert len(suspended) == 1 and suspended[0].reason == "Impago"
    assert len(updated) == 1 and updated[0].reason is None
    assert _fresh(db, cid).is_active is False


def test_reactivate_emits_reactivated_with_reason(client, db, world):
    cid = world.suspended.id
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{cid}", json={"is_active": True, "reason": "Pago recibido"})

    assert resp.status_code == 200, resp.text
    rows = _audit_rows(db, "company.reactivated", cid)
    assert len(rows) == 1
    assert rows[0].reason == "Pago recibido"
    assert rows[0].old_value == {"is_active": False}
    assert rows[0].new_value == {"is_active": True}
    assert _fresh(db, cid).is_active is True


def test_put_rejects_reason_longer_than_500_chars(client, db, world):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json={"is_active": False, "reason": "x" * 501})

    assert resp.status_code == 422, resp.text
    assert _fresh(db, world.company.id).is_active is True
    assert _audit_count(db) == before


@pytest.mark.parametrize("field", ["tax_config", "worklog_definitions", "settings", "platform_settings"])
def test_put_rejects_explicit_null_json_field(client, db, world, field):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json={field: None})

    assert resp.status_code == 422, resp.text
    assert _audit_count(db) == before


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({}, id="empty_body"),
        pytest.param({"name": ESCUELA_NORTE}, id="same_name"),
        pytest.param({"is_active": True}, id="same_is_active"),
        pytest.param({"is_managed": False}, id="same_is_managed"),
        pytest.param({"tax_config": TAX_CONFIG}, id="same_tax_config"),
        pytest.param({"settings": SETTINGS}, id="same_settings"),
        pytest.param({"worklog_definitions": DEFINITIONS}, id="same_worklog_definitions"),
        pytest.param(
            {"platform_settings": {"plan": None, "limits": {"max_monitors": None, "max_managers": None}, "modules": {}}},
            id="same_platform_settings_defaults",
        ),
    ],
)
def test_put_without_changes_returns_200_and_writes_no_audit(client, db, world, payload):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json=payload)

    assert resp.status_code == 200, resp.text
    _assert_full(resp.json())
    assert resp.json()["name"] == ESCUELA_NORTE
    assert _audit_count(db) == before


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"is_active": None}, id="is_active_null"),
        pytest.param({"is_managed": None}, id="is_managed_null"),
        pytest.param({"name": ""}, id="empty_name"),
        pytest.param({"name": None}, id="null_name"),
        pytest.param({"name": "x" * 121}, id="name_121_chars"),
        pytest.param({"settings": {"cost_markup": 1.2}}, id="cost_markup_in_settings"),
        pytest.param({"tax_config": {"iva": 2}}, id="tax_rate_above_one"),
        pytest.param({"tax_config": {"irpf": 0.7, "ss": 0.4}}, id="tax_sum_above_one"),
        pytest.param({"worklog_definitions": {"g": {"unit": "weeks", "label": "G"}}}, id="invalid_unit"),
    ],
)
def test_put_rejects_invalid_payload_with_422(client, db, world, payload):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json=payload)

    assert resp.status_code == 422, resp.text
    assert _audit_count(db) == before


def test_put_unknown_company_returns_404_with_detail(client, db, world):
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{uuid.uuid4()}", json={"name": "Fantasma"})

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == MSG_NOT_FOUND


def test_put_returns_full_view(client, world):
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{world.company.id}", json={"name": "Otra"})

    assert resp.status_code == 200, resp.text
    _assert_full(resp.json())
    assert resp.json()["name"] == "Otra"


def test_suspension_invalidates_cached_access_for_worker(client, world):
    """Tras suspender, un worker con la cache de acceso caliente recibe 403 en la siguiente llamada."""
    cid = world.company.id
    as_user(client, world.worker, world.company)
    warm = client.get(f"{BASE}/{cid}")
    assert warm.status_code == 200, warm.text

    as_user(client, world.pa, world.company)
    suspend = client.put(f"{BASE}/{cid}", json={"is_active": False})
    assert suspend.status_code == 200, suspend.text

    as_user(client, world.worker, world.company)
    resp = client.get(f"{BASE}/{cid}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


# --- 4. Borrado: 204 o 409 con motivos ---


def test_delete_empty_company_returns_204_and_audits_snapshot(client, db, world):
    empty = make_company(db, name="Vacia", is_managed=True)
    cid = empty.id
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{cid}")

    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    assert _fresh(db, cid) is None
    rows = _audit_rows(db, "company.deleted", cid)
    assert len(rows) == 1
    assert rows[0].actor_user_id == world.pa.id
    assert rows[0].old_value == {"name": "Vacia", "is_active": True, "is_managed": True}


def test_delete_company_with_members_returns_409_without_deleting(client, db, world):
    cid = world.company.id
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{cid}")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_DELETE_BLOCKED + "2 miembros"
    assert _fresh(db, cid) is not None
    assert _audit_rows(db, "company.deleted", cid) == []


def test_delete_company_with_shifts_only_lists_shifts(client, db, world):
    shifty = make_company(db, name="Con turnos")
    make_work_log(db, world.pa, shifty)
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{shifty.id}")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_DELETE_BLOCKED + "1 turnos"
    assert _fresh(db, shifty.id) is not None


def test_delete_company_with_subscription_lists_subscriptions(client, db, world):
    subscribed = make_company(db, name="Suscrita")
    module = models.AppModule(code_name="export_pdf", name="Exportar PDF", is_active=True)
    db.add(module)
    db.commit()
    db.add(
        models.ModuleSubscription(
            module_id=module.id,
            company_id=subscribed.id,
            status=models.SubscriptionStatus.active,
        )
    )
    db.commit()
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{subscribed.id}")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_DELETE_BLOCKED + "1 suscripciones"
    assert _fresh(db, subscribed.id) is not None


def test_delete_company_lists_all_blockers_separated_by_comma(client, db, world):
    cid = world.company.id
    make_work_log(db, world.pa, world.company)
    module = models.AppModule(code_name="coordination", name="Coordinacion", is_active=True)
    db.add(module)
    db.commit()
    db.add(
        models.ModuleSubscription(
            module_id=module.id,
            company_id=cid,
            status=models.SubscriptionStatus.active,
        )
    )
    db.commit()
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{cid}")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_DELETE_BLOCKED + "2 miembros, 1 turnos, 1 suscripciones"
    assert _fresh(db, cid) is not None


def test_delete_unknown_company_returns_404_with_detail(client, world):
    as_user(client, world.pa, world.company)

    resp = client.delete(f"{BASE}/{uuid.uuid4()}")

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == MSG_NOT_FOUND


# --- 5. Lectura de una empresa: vista completa, reducida y anti-enumeracion ---


def test_get_company_pa_acting_gets_full_view(client, world):
    as_user(client, world.pa, world.company)

    resp = client.get(f"{BASE}/{world.company.id}")

    assert resp.status_code == 200, resp.text
    _assert_full(resp.json())
    assert resp.json()["id"] == str(world.company.id)
    assert resp.json()["settings"] == {"default_is_gross": False}
    assert resp.json()["platform_settings"] == {
        "plan": None,
        "limits": {"max_monitors": None, "max_managers": None},
        "modules": {},
    }


@pytest.mark.parametrize(
    "actor, role",
    [
        pytest.param("manager", "manager", id="manager"),
        pytest.param("worker", "worker", id="worker"),
        pytest.param("pa_view_as_worker", "worker", id="pa_view_as_worker"),
        pytest.param("pa_view_as_manager", "manager", id="pa_view_as_manager"),
    ],
)
def test_get_company_gets_reduced_view_for_non_acting_pa(client, world, actor, role):
    _act(client, world, actor)

    resp = client.get(f"{BASE}/{world.company.id}")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    _assert_reduced(body, role=role)
    assert body["id"] == str(world.company.id)
    assert body["is_managed"] is False
    assert body["is_active_member"] is True
    assert body["worklog_definitions"] == DEFINITIONS
    assert body["tax_config"] == TAX_CONFIG
    assert "settings" not in body
    assert "platform_settings" not in body
    # R-TAR-05: is_gross del miembro (factory = True); null cuando el PA no tiene membresia
    assert body["is_gross"] is (None if actor.startswith("pa") else True)


@pytest.mark.parametrize("actor", ["manager", "worker"])
def test_get_suspended_company_returns_403_for_members(client, world, actor):
    as_user(client, getattr(world, actor), world.suspended)

    resp = client.get(f"{BASE}/{world.suspended.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


def test_no_access_to_foreign_company_is_identical_to_missing_company(client, world):
    """Anti-enumeracion: una empresa ajena y una inexistente responden exactamente igual."""
    as_user(client, world.worker, world.company)
    foreign = client.get(f"{BASE}/{world.other.id}")
    missing = client.get(f"{BASE}/{uuid.uuid4()}")

    assert foreign.status_code == 403, foreign.text
    assert missing.status_code == 403, missing.text
    assert foreign.json() == missing.json()
    assert foreign.json()["detail"] == MSG_NO_ACCESS


def test_manager_foreign_company_is_identical_to_missing_company(client, world):
    as_user(client, world.manager, world.company)
    foreign = client.get(f"{BASE}/{world.other.id}")
    missing = client.get(f"{BASE}/{uuid.uuid4()}")

    assert foreign.status_code == 403, foreign.text
    assert foreign.json() == missing.json()
    assert foreign.json()["detail"] == MSG_NO_ACCESS


def test_pa_acting_on_missing_company_returns_404(client, world):
    as_user(client, world.pa, world.company)

    resp = client.get(f"{BASE}/{uuid.uuid4()}")

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == MSG_NOT_FOUND


def test_manager_with_token_of_other_company_gets_switch_company(client, db, world):
    """Un manager de A y B con token de B no puede leer A sin cambiar de scope."""
    both = make_user(db)
    make_member(db, both, world.company, role="manager")
    make_member(db, both, world.other, role="manager")
    as_user(client, both, world.other)

    resp = client.get(f"{BASE}/{world.company.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY


def test_manager_of_company_a_cannot_read_company_b(client, world):
    as_user(client, world.manager, world.company)

    resp = client.get(f"{BASE}/{world.other.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS


# --- 6. Listado: paginacion, orden y include=members ---


def test_list_returns_items_and_total_for_pa(client, db, world):
    as_user(client, world.pa, world.company)

    resp = client.get(BASE)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"items", "total"}
    assert body["total"] == _company_count(db)
    assert len(body["items"]) == body["total"]
    for item in body["items"]:
        _assert_full(item)
        assert "members" not in item


def test_list_total_is_independent_of_page_size(client, db, world):
    as_user(client, world.pa, world.company)
    total = _company_count(db)

    page = client.get(f"{BASE}?limit=1&skip=0")
    beyond = client.get(f"{BASE}?skip={total}")

    assert page.status_code == 200, page.text
    assert len(page.json()["items"]) == 1
    assert page.json()["total"] == total
    assert beyond.status_code == 200, beyond.text
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == total


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("limit=0", id="limit_zero"),
        pytest.param("limit=2001", id="limit_above_2000"),
        pytest.param("skip=-1", id="negative_skip"),
    ],
)
def test_list_rejects_out_of_range_pagination(client, world, query):
    as_user(client, world.pa, world.company)

    resp = client.get(f"{BASE}?{query}")

    assert resp.status_code == 422, resp.text


def test_list_orders_by_name_then_id(client, db, world):
    make_company(db, name="Igual")
    make_company(db, name="Igual")
    make_company(db, name="Alfa")
    as_user(client, world.pa, world.company)

    resp = client.get(BASE)

    assert resp.status_code == 200, resp.text
    keys = [(item["name"], uuid.UUID(item["id"]).int) for item in resp.json()["items"]]
    assert keys == sorted(keys)


def test_list_include_members_adds_members_to_each_item(client, world):
    as_user(client, world.pa, world.company)

    resp = client.get(f"{BASE}?include=members")

    assert resp.status_code == 200, resp.text
    items = {item["id"]: item for item in resp.json()["items"]}
    for item in items.values():
        assert set(item) == FULL_KEYS | {"members"}, sorted(item)
    members = items[str(world.company.id)]["members"]
    assert {member["user_id"] for member in members} == {str(world.manager.id), str(world.worker.id)}
    for member in members:
        assert set(member) == MEMBER_KEYS, sorted(member)
        assert set(member["user"]) == MEMBER_USER_KEYS, sorted(member["user"])
    _assert_snake_case(resp.json())


def test_list_without_include_has_no_members_key(client, world):
    as_user(client, world.pa, world.company)

    resp = client.get(BASE)

    assert resp.status_code == 200, resp.text
    assert all("members" not in item for item in resp.json()["items"])


def test_list_include_members_is_forbidden_for_manager(client, world):
    as_user(client, world.manager, world.company)

    resp = client.get(f"{BASE}?include=members")

    assert resp.status_code == 403, resp.text


def test_company_without_manager_is_a_valid_state_for_pa(client, db, world):
    """E7: una empresa sin gestor se lee, se edita, aparece en el listado y se borra si esta vacia."""
    orphan = make_company(db, name="Sin gestor")
    as_user(client, world.pa, world.company)

    read = client.get(f"{BASE}/{orphan.id}")
    edit = client.put(f"{BASE}/{orphan.id}", json={"name": "Gestionada despues"})
    listed = client.get(BASE)
    deleted = client.delete(f"{BASE}/{orphan.id}")

    assert read.status_code == 200, read.text
    _assert_full(read.json())
    assert edit.status_code == 200, edit.text
    assert edit.json()["name"] == "Gestionada despues"
    assert listed.status_code == 200, listed.text
    assert str(orphan.id) in _ids(listed.json()["items"])
    assert deleted.status_code == 204, deleted.text
    assert _fresh(db, orphan.id) is None


# --- 7. Snake_case en todas las respuestas ---


def test_every_v2_company_response_is_snake_case(client, world):
    cid = str(world.company.id)
    as_user(client, world.pa, world.company)
    pa_responses = [
        client.get(BASE),
        client.get(f"{BASE}?include=members"),
        client.get(f"{BASE}/{cid}"),
        client.get(ME_COMPANIES),
        client.get(f"/v2/users/{world.worker.id}/companies"),
        client.post(BASE, json={"name": "Alta snake", "tax_config": TAX_CONFIG}),
        client.put(f"{BASE}/{cid}", json={"name": "Snake editada"}),
    ]
    _act(client, world, "manager")
    manager_read = client.get(f"{BASE}/{cid}")
    for resp in pa_responses + [manager_read]:
        assert resp.status_code in (200, 201), resp.text
        _assert_snake_case(resp.json())


# --- 8. Mi lista de empresas: /v2/me/companies ---


def test_me_companies_pa_acting_returns_empty_list(client, db, world):
    """R-ACC-26 / R-ACC-81: el PA no tiene membresias; lista todas desde /v2/admin/companies."""
    as_user(client, world.pa, world.company)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert resp.json() == []


def test_me_companies_worker_lists_only_own_active_memberships(client, db, world):
    stranger = make_company(db, name="Ajena")
    inactive = make_company(db, name="Membresia inactiva")
    make_member(db, world.worker, inactive, is_active=False)
    as_user(client, world.worker, world.company)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert isinstance(resp.json(), list)
    assert resp.json() == [{"id": str(world.company.id), "name": world.company.name, "role": "worker"}]
    assert str(stranger.id) not in _ids(resp.json())
    assert str(world.suspended.id) not in _ids(resp.json())


def test_me_companies_manager_lists_own_company_with_manager_role(client, db, world):
    second = make_company(db, name="Escuela Secundaria")
    make_member(db, world.manager, second, role="worker")
    as_user(client, world.manager, world.company)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    by_id = {item["id"]: item for item in resp.json()}
    assert by_id == {
        str(world.company.id): {"id": str(world.company.id), "name": world.company.name, "role": "manager"},
        str(second.id): {"id": str(second.id), "name": second.name, "role": "worker"},
    }
    for item in resp.json():
        assert set(item) == {"id", "name", "role"}


def test_me_companies_requires_authentication(client, world):
    client.cookies.clear()

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 401, resp.text


# R-ACC-26 / "ver como" (seccion 8 de la issue #440): el PA con view_as lista solo la empresa
# del token (cid), con el rol del modo activo, sin necesitar membresia.
def test_me_companies_pa_view_as_manager_lists_token_company_with_manager_role(client, db, world):
    """El PA en 'ver como manager' ve exactamente su empresa activa con role 'manager'."""
    as_user(client, world.pa, world.company, claims=VIEW_AS_MANAGER)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert resp.json() == [{"id": str(world.company.id), "name": world.company.name, "role": "manager"}]


def test_me_companies_pa_view_as_manager_lists_suspended_token_company(client, db, world):
    """El PA revisa tambien empresas suspendidas en 'ver como' (coherente con authorize_company)."""
    suspended = make_company(db, name="Suspendida", is_active=False)
    as_user(client, world.pa, suspended, claims=VIEW_AS_MANAGER)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert resp.json() == [{"id": str(suspended.id), "name": "Suspendida", "role": "manager"}]


def test_me_companies_pa_view_as_worker_lists_token_company_with_worker_role(client, db, world):
    """El PA en 'ver como worker' ve su empresa activa con role 'worker'."""
    as_user(client, world.pa, world.company, claims=VIEW_AS_WORKER)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 1, resp.text
    assert resp.json()[0] == {"id": str(world.company.id), "name": world.company.name, "role": "worker"}


# R-ACC-26: el PA sin contexto de empresa (sin cid ni view_as) no tiene lista de empresas propias.
def test_me_companies_pa_without_cid_and_without_view_as_returns_empty_list(client, db, world):
    as_user(client, world.pa, None)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert resp.json() == []


# R-ACC-26 / aislamiento: un manager normal solo ve las empresas de sus membresias activas.
def test_me_companies_manager_of_a_does_not_list_other_company_b(client, db, world):
    manager_a = make_user(db)
    make_member(db, manager_a, world.company, role="manager")
    as_user(client, manager_a, world.company)

    resp = client.get(ME_COMPANIES)

    assert resp.status_code == 200, resp.text
    assert _ids(resp.json()) == {str(world.company.id)}
    assert str(world.other.id) not in _ids(resp.json())


# R-ACC-26 / "ver como" de solo lectura: la lista no habilita escrituras en la empresa vista.
def test_view_as_manager_pa_can_read_members_but_write_is_403_read_only(client, db, world):
    """PA en 'ver como manager': lectura de miembros 200; escritura sobre la empresa 403 con
    el mensaje de solo lectura de access_policy."""
    cid = str(world.company.id)
    as_user(client, world.pa, world.company, claims=VIEW_AS_MANAGER)

    read = client.get(f"{BASE}/{cid}/members")
    write = client.put(f"{BASE}/{cid}", json={"name": "Escritura en ver como"})

    assert read.status_code == 200, read.text
    assert write.status_code == 403, write.text
    assert write.json()["detail"] == MSG_VIEW_AS_READONLY
    assert _fresh(db, world.company.id).name == ESCUELA_NORTE


# --- 9. Empresas de un usuario: /v2/users/{id}/companies ---


def test_user_companies_pa_acting_returns_all_including_inactive(client, db, world):
    """R-ACC-59: el PA ve todas las empresas de otro usuario."""
    inactive = make_company(db, name="Membresia desactivada")
    make_member(db, world.worker, inactive, is_active=False)
    as_user(client, world.pa, world.company)

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 200, resp.text
    assert isinstance(resp.json(), list)
    assert _ids(resp.json()) == {str(world.company.id), str(world.suspended.id), str(inactive.id)}
    by_id = {item["id"]: item for item in resp.json()}
    _assert_full_with_membership(by_id[str(world.company.id)], role="worker")
    _assert_full_with_membership(by_id[str(inactive.id)], role="worker", is_active_member=False)
    for item in resp.json():
        assert set(item) == FULL_KEYS | MEMBERSHIP_KEYS, sorted(item)


def test_user_companies_pa_full_view_carries_target_membership_not_actor_membership(client, db, world):
    """role y rates_config son los del usuario objetivo en cada empresa, no los del PA ni de otra empresa."""
    rates = {"particular": {"base_rate": 33.5, "tax_overrides": {}}}
    target = make_user(db)
    make_member(db, target, world.company, role="manager", rates_config=rates, is_gross=True)
    make_member(db, target, world.other, role="worker", rates_config={}, is_gross=False)
    as_user(client, world.pa, world.company)

    resp = client.get(f"/v2/users/{target.id}/companies")

    assert resp.status_code == 200, resp.text
    by_id = {item["id"]: item for item in resp.json()}
    assert set(by_id) == {str(world.company.id), str(world.other.id)}
    assert by_id[str(world.company.id)]["role"] == "manager"
    assert by_id[str(world.company.id)]["rates_config"] == rates
    assert by_id[str(world.other.id)]["role"] == "worker"
    assert by_id[str(world.other.id)]["rates_config"] == {}
    # R-TAR-05: is_gross del miembro objetivo en cada empresa
    assert by_id[str(world.company.id)]["is_gross"] is True
    assert by_id[str(world.other.id)]["is_gross"] is False


def test_user_companies_pa_inactive_member_is_reflected(client, db, world):
    target = make_user(db)
    make_member(db, target, world.company, role="worker", is_active=False)
    as_user(client, world.pa, world.company)

    resp = client.get(f"/v2/users/{target.id}/companies")

    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 1
    _assert_full_with_membership(resp.json()[0], role="worker", is_active_member=False)


def test_user_companies_manager_reduced_view_keeps_membership_and_hides_management_fields(client, db, world):
    """Vista reducida: misma forma que v1 (role, is_active_member y rates_config del objetivo; nada mas de gestion)."""
    rates = {"particular": {"base_rate": 18.0, "tax_overrides": {}}}
    target = make_user(db)
    make_member(db, target, world.company, role="worker", rates_config=rates, is_gross=True)
    as_user(client, world.manager, world.company)

    resp = client.get(f"/v2/users/{target.id}/companies")

    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 1
    body = resp.json()[0]
    _assert_reduced(body, role="worker")
    assert body["is_active_member"] is True
    assert body["rates_config"] == rates
    assert body["is_gross"] is True  # R-TAR-05


def test_user_companies_manager_only_reveals_token_company(client, db, world):
    """R-ACC-60: el manager de A y B con token de A solo ve la empresa del token, aunque el usuario pertenezca a B."""
    make_member(db, world.manager, world.other, role="manager")
    make_member(db, world.worker, world.other, role="worker")
    as_user(client, world.manager, world.company)

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 200, resp.text
    assert _ids(resp.json()) == {str(world.company.id)}
    _assert_reduced(resp.json()[0], role="worker")


def test_user_companies_manager_gets_empty_list_when_target_is_inactive_member(client, db, world):
    target = make_user(db)
    make_member(db, target, world.company, role="worker", is_active=False)
    as_user(client, world.manager, world.company)

    resp = client.get(f"/v2/users/{target.id}/companies")

    assert resp.status_code == 200, resp.text
    assert resp.json() == []


def test_user_companies_manager_without_token_company_is_forbidden(client, world):
    as_user(client, world.manager)

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 403, resp.text


@pytest.mark.parametrize(
    "actor",
    [
        pytest.param("worker", id="worker"),
        pytest.param("pa_view_as_worker", id="pa_view_as_worker"),
    ],
)
def test_user_companies_forbidden_for_worker_and_pa_view_as(client, world, actor):
    """R-ACC-59: el worker recibe 403 al pedir las empresas de otro usuario."""
    _act(client, world, actor)

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 403, resp.text


# --- 10. Casos portados desde tests/routers/test_company_admin.py y test_company_views.py (PR-21.0) ---


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"tax_config": {"social_security": 0.1}}, id="tax_config"),
        pytest.param(
            {"worklog_definitions": {"guardia": {"unit": "hours", "label": "G"}}},
            id="worklog_definitions",
        ),
        pytest.param({"settings": {"default_is_gross": True}}, id="settings"),
        pytest.param({"platform_settings": {"plan": "pro"}}, id="platform_settings"),
    ],
)
def test_manager_cannot_change_company_via_pa_put_endpoint(client, db, world, payload):
    cid = world.company.id
    before = copy.deepcopy(
        {
            "tax_config": world.company.tax_config,
            "worklog_definitions": world.company.worklog_definitions,
            "settings": world.company.settings,
        }
    )
    as_user(client, world.manager, world.company)

    resp = client.put(f"{BASE}/{cid}", json=payload)

    assert resp.status_code == 403, resp.text
    company = _fresh(db, cid)
    after = {
        "tax_config": company.tax_config,
        "worklog_definitions": company.worklog_definitions,
        "settings": company.settings,
    }
    assert after == before


def test_managed_change_keeps_existing_shift_amounts(client, db, world):
    """El evento company.managed_changed ya lo cubre test_put_emits_single_event_with_old_and_new_value;
    aqui se comprueba que cambiar is_managed no recalcula los turnos existentes."""
    shift = make_work_log(db, world.worker, world.company, net_amount=40.0)
    shift_id = shift.id
    as_user(client, world.pa, world.company)

    resp = client.put(f"{BASE}/{world.company.id}", json={"is_managed": True})

    assert resp.status_code == 200, resp.text
    assert resp.json()["is_managed"] is True
    db.expire_all()
    assert db.get(models.WorkLog, shift_id).net_amount == 40.0


def test_suspension_blocks_manager_with_token_still_valid(client, db, world):
    """Un manager con un token ya emitido (mismo jti) pierde el acceso a los miembros al suspender la empresa."""
    cid = world.company.id
    manager_token = make_token(world.manager, world.company)
    client.cookies.clear()
    client.cookies.set("access_token", manager_token)
    warm = client.get(f"{BASE}/{cid}/members")
    assert warm.status_code == 200, warm.text

    as_user(client, world.pa, world.company)
    suspend = client.put(f"{BASE}/{cid}", json={"is_active": False})
    assert suspend.status_code == 200, suspend.text

    client.cookies.clear()
    client.cookies.set("access_token", manager_token)
    resp = client.get(f"{BASE}/{cid}/members")

    assert resp.status_code == 403, resp.text


def test_admin_companies_pa_acting_reports_is_active_and_is_managed(client, db, world):
    flagged = make_company(db, name="Suspendida y gestionada", is_active=False, is_managed=True)
    as_user(client, world.pa)

    resp = client.get("/v2/admin/companies")

    assert resp.status_code == 200, resp.text
    entries = {item["id"]: item for item in resp.json()["items"]}
    assert entries[str(flagged.id)]["is_active"] is False
    assert entries[str(flagged.id)]["is_managed"] is True


def test_reduced_endpoints_never_expose_company_or_member_settings(client, db, world):
    """Ni /v2/me/companies ni /v2/companies/{id} exponen settings de empresa ni platform_settings a no-PA."""
    member = db.query(models.CompanyMember).filter_by(user_id=world.worker.id, company_id=world.company.id).one()
    member.settings = {
        "ui_preferences": {"theme": "dark"},
        "business_logic": {"price_type": "gross"},
        "allowed_rates": ["hack"],
    }
    db.commit()
    as_user(client, world.worker, world.company)

    listed = client.get(ME_COMPANIES)
    detail = client.get(f"{BASE}/{world.company.id}")

    assert listed.status_code == 200, listed.text
    assert set(listed.json()[0]) == {"id", "name", "role"}
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert "settings" not in body
    assert "platform_settings" not in body


def test_user_companies_manager_with_token_where_only_worker_is_403(client, db, world):
    """Manager de world.company, pero con el token apuntando a una empresa donde solo es worker."""
    worker_side = make_company(db, name="Donde solo es worker")
    make_member(db, world.manager, worker_side, role="worker")
    make_member(db, world.worker, worker_side, role="worker")
    as_user(client, world.manager, worker_side, claims={"role": "worker"})

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 403, resp.text


def test_user_companies_pa_view_as_manager_reveals_only_token_company(client, db, world):
    """PA en 'ver como manager': vista reducida y solo la empresa del token, aunque el usuario este en mas."""
    other = make_company(db, name="Escuela Otra")
    make_member(db, world.pa, world.company, role="manager")
    make_member(db, world.pa, other, role="manager")
    make_member(db, world.worker, other, role="worker")
    as_user(client, world.pa, world.company, claims=VIEW_AS_MANAGER)

    resp = client.get(f"/v2/users/{world.worker.id}/companies")

    assert resp.status_code == 200, resp.text
    assert _ids(resp.json()) == {str(world.company.id)}
    _assert_reduced(resp.json()[0], role="worker")


# --- 7. Portados de tests/routers/test_company_contracts.py, test_tax_calculation.py,
#        test_company_access.py, test_governance.py y test_daily_report.py (retirada de v1, PR-21) ---

SETTINGS_OUTSIDE_CONTRACT = [
    pytest.param({"allow_tutorial": True}, id="allow_tutorial_retirada"),
    pytest.param({"allow_coordination": False}, id="allow_coordination_retirada"),
    pytest.param({"is_managed": True}, id="is_managed_retirada"),
    pytest.param({"business_logic": {"price_type": "net"}}, id="business_logic_retirada"),
    pytest.param({"worker_experience": {"input_mode": "manual_single"}}, id="worker_experience_retirada"),
    pytest.param({"ui_customization": {"labels": {"worklog": "Turno"}}}, id="ui_customization_retirada"),
    pytest.param({"modules": {"reports": True}}, id="modules_pertenece_a_plataforma"),
    pytest.param({"allowed_rates": ["particular"]}, id="allowed_rates_retirada"),
    pytest.param({"price_type": "net"}, id="price_type_retirada"),
    pytest.param({"clave_inventada": 1}, id="clave_desconocida"),
    pytest.param({"default_is_gross": "si"}, id="default_is_gross_no_booleano"),
]


@pytest.mark.parametrize("settings", SETTINGS_OUTSIDE_CONTRACT)
def test_put_rejects_settings_outside_contract_and_keeps_previous(client, db, world, settings):
    as_user(client, world.pa, world.company)
    before = dict(_fresh(db, world.company.id).settings or {})

    resp = client.put(f"{BASE}/{world.company.id}", json={"settings": settings})

    assert resp.status_code == 422, resp.text
    assert dict(_fresh(db, world.company.id).settings or {}) == before


WORKLOG_DEFINITIONS_OUTSIDE_CONTRACT = [
    pytest.param({"guardia": {"is_range": True, "label": "Guardia"}}, id="sin_unit_con_is_range"),
    pytest.param({"guardia": {"unit": "hours", "label": "Guardia", "fields": []}}, id="fields_retirado"),
    pytest.param({"guardia": {"unit": "hours", "label": "x" * 61}}, id="label_de_61_caracteres"),
    pytest.param({"guardia": {"unit": "hours", "label": ""}}, id="label_vacio"),
    pytest.param({"": {"unit": "hours", "label": "Guardia"}}, id="clave_vacia"),
]


@pytest.mark.parametrize("definitions", WORKLOG_DEFINITIONS_OUTSIDE_CONTRACT)
def test_put_rejects_worklog_definitions_outside_contract(client, db, world, definitions):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json={"worklog_definitions": definitions})

    assert resp.status_code == 422, resp.text
    assert _fresh(db, world.company.id).worklog_definitions == DEFINITIONS
    assert _audit_count(db) == before


def test_get_company_pa_returns_settings_with_defaults(client, db):
    company = make_company(db, name="Sin ajustes")
    pa = make_user(db, role="admin")
    as_user(client, pa, company)

    resp = client.get(f"{BASE}/{company.id}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["settings"] == {"default_is_gross": False}
    assert resp.json()["platform_settings"] == {
        "plan": None,
        "limits": {"max_monitors": None, "max_managers": None},
        "modules": {},
    }


def test_create_company_rejects_null_tax_config(client, db, world):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Nula", "tax_config": None})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


@pytest.mark.parametrize(
    "tax_config",
    [
        pytest.param({"IRPF": True}, id="bool"),
        pytest.param({"IRPF": "x"}, id="texto_no_numerico"),
    ],
)
def test_create_company_rejects_tax_rate_of_wrong_type(client, db, world, tax_config):
    as_user(client, world.pa, world.company)
    before = _company_count(db)

    resp = client.post(BASE, json={"name": "Impuestos malos", "tax_config": tax_config})

    assert resp.status_code == 422, resp.text
    assert _company_count(db) == before


def test_create_company_stores_free_taxes(client, db, world):
    as_user(client, world.pa, world.company)
    tax_config = {"IRPF": 0.15, "Seguridad Social": 0}

    resp = client.post(BASE, json={"name": "Libres", "tax_config": tax_config})

    assert resp.status_code == 201, resp.text
    assert resp.json()["tax_config"] == tax_config
    stored = db.query(models.Company).filter_by(name="Libres").one()
    assert stored.tax_config == tax_config


@pytest.mark.parametrize(
    "tax_config",
    [
        pytest.param({"IRPF": "x"}, id="texto_no_numerico"),
        pytest.param({"IRPF": None}, id="valor_null"),
    ],
)
def test_put_rejects_tax_config_with_wrong_rate_type(client, db, world, tax_config):
    as_user(client, world.pa, world.company)
    before = _audit_count(db)

    resp = client.put(f"{BASE}/{world.company.id}", json={"tax_config": tax_config})

    assert resp.status_code == 422, resp.text
    assert _fresh(db, world.company.id).tax_config == TAX_CONFIG
    assert _audit_count(db) == before


def test_saved_work_log_does_not_change_when_company_taxes_are_edited(client, db, world):
    company = make_company(db, tax_config={"IRPF": 0.15})
    worker = make_user(db)
    make_member(
        db,
        worker,
        company,
        role="worker",
        rates_config={"particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {}}},
    )
    use_case = CreateWorkLogUseCase(
        work_log_repo=SqlAlchemyWorkLogRepository(db),
        company_repo=SqlAlchemyCompanyRepository(db),
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        user_repo=SqlAlchemyUserRepository(db),
        cache=RedisDashboardCache(),
    )
    work_log = asyncio.run(
        use_case.execute(
            data={
                "type": "particular",
                "start_date": date(2026, 1, 10),
                "end_date": date(2026, 1, 10),
                "start_time": time(9, 0),
                "end_time": time(11, 0),
                "duration": None,
                "extra_data": {},
                "description": None,
                "user_id": worker.id,
                "company_id": company.id,
            }
        )
    ).log
    work_log_id = work_log.id
    net_before = float(work_log.net_amount)
    snapshot_before = copy.deepcopy(work_log.calculation_snapshot)

    as_user(client, world.pa, company)
    resp = client.put(f"{BASE}/{company.id}", json={"tax_config": {"IRPF": 0.5, "Mutua": 0.1}})
    assert resp.status_code == 200, resp.text

    db.expire_all()
    reloaded = db.query(models.WorkLog).filter_by(id=work_log_id).one()
    assert float(reloaded.net_amount) == net_before
    assert reloaded.calculation_snapshot == snapshot_before


def test_get_suspended_company_is_readable_by_pa(client, world):
    as_user(client, world.pa, world.suspended)

    resp = client.get(f"{BASE}/{world.suspended.id}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is False


def test_view_as_claim_without_company_is_ignored_for_pa(client, db, world):
    as_user(client, world.pa, None, claims=VIEW_AS_WORKER)

    resp = client.put(f"{BASE}/{world.company.id}", json={"name": "Modificada"})

    assert resp.status_code == 200, resp.text
    assert _fresh(db, world.company.id).name == "Modificada"


def test_worker_with_token_of_other_company_gets_switch_company(client, db, world):
    both = make_user(db)
    make_member(db, both, world.company, role="worker")
    make_member(db, both, world.other, role="worker")
    as_user(client, both, world.other)

    resp = client.get(f"{BASE}/{world.company.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY


def test_malformed_company_id_returns_422(client, world):
    as_user(client, world.pa)

    resp = client.get(f"{BASE}/no-es-un-uuid")

    assert resp.status_code == 422, resp.text


def test_worker_with_daily_report_module_in_two_companies_cannot_list_companies(client, db, world):
    # El modulo de parte diario no concede acceso al listado de empresas: solo el PA lo ve.
    user = make_user(db)
    make_member(db, user, world.company, role="worker")
    make_member(db, user, world.other, role="worker")
    module = db.query(models.AppModule).filter(models.AppModule.code_name == "worker_daily_report").first()
    if module is None:
        module = models.AppModule(code_name="worker_daily_report", name="Parte diario", is_active=True)
        db.add(module)
        db.flush()
    for company in (world.company, world.other):
        db.add(
            models.ModuleSubscription(
                module_id=module.id,
                company_id=company.id,
                status=models.SubscriptionStatus.active,
            )
        )
    db.commit()
    as_user(client, user, world.company, claims={"role": "worker"})

    resp = client.get(BASE)

    assert resp.status_code == 403, resp.text


# --- 8. Repaso de dominio (#138): settings de manager, tipos inactivos y borrado seguro ---


def test_manager_can_read_and_update_own_company_settings(client, db, world):
    cid = world.company.id
    as_user(client, world.manager, world.company)

    get_resp = client.get(f"{BASE}/{cid}/settings")
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["settings"] == {"default_is_gross": False}

    before_audit = _audit_count(db)
    no_change = client.put(f"{BASE}/{cid}/settings", json={"settings": {"default_is_gross": False}})
    assert no_change.status_code == 200, no_change.text
    assert _audit_count(db) == before_audit

    updated = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "settings": {"default_is_gross": True},
            "tax_config": {"social_security": 0.08},
            "worklog_definitions": {
                "particular": {
                    "unit": "hours",
                    "label": "Particular",
                    "options": [{"name": "extra", "per_unit": False}],
                    "is_active": True,
                }
            },
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["settings"] == {"default_is_gross": True}
    assert body["tax_config"] == {"social_security": 0.08}
    # R-TAR-17: la opcion se guarda y devuelve como objeto {name, per_unit}
    assert body["worklog_definitions"]["particular"]["options"] == [{"name": "extra", "per_unit": False}]
    assert _audit_count(db) == before_audit + 3


def test_worklog_options_as_strings_are_rejected_with_422_and_nothing_changes(client, db, world):
    # R-TAR-17: options solo admite objetos; una cadena responde 422 y no altera la configuracion
    cid = world.company.id
    as_user(client, world.manager, world.company)
    before = client.get(f"{BASE}/{cid}/settings")
    assert before.status_code == 200, before.text
    before_audit = _audit_count(db)

    resp = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "particular": {"unit": "hours", "label": "Particular", "options": ["extra"], "is_active": True}
            }
        },
    )

    assert resp.status_code == 422, resp.text
    after = client.get(f"{BASE}/{cid}/settings")
    assert after.status_code == 200, after.text
    assert after.json() == before.json()
    assert _audit_count(db) == before_audit


def test_worklog_option_per_unit_true_is_saved_and_returned_as_sent(client, db, world):
    # R-TAR-17: el modo por unidad del plus se guarda y se devuelve tal cual
    cid = world.company.id
    as_user(client, world.manager, world.company)
    definitions = {
        "particular": {
            "unit": "hours",
            "label": "Particular",
            "options": [{"name": "nocturno", "per_unit": True}, {"name": "dieta", "per_unit": False}],
            "is_active": True,
        }
    }

    resp = client.put(f"{BASE}/{cid}/settings", json={"worklog_definitions": definitions})

    assert resp.status_code == 200, resp.text
    assert resp.json()["worklog_definitions"] == definitions
    get_resp = client.get(f"{BASE}/{cid}/settings")
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["worklog_definitions"] == definitions


def test_resending_equivalent_options_does_not_audit_but_changing_per_unit_does(client, db, world):
    # R-EMP-16 y R-TAR-17: objetos equivalentes a lo guardado no son cambio; cambiar per_unit si lo es
    cid = world.company.id
    as_user(client, world.manager, world.company)

    def _definitions(options):
        return {"particular": {"unit": "hours", "label": "Particular", "options": options, "is_active": True}}

    first = client.put(
        f"{BASE}/{cid}/settings", json={"worklog_definitions": _definitions([{"name": "extra", "per_unit": False}])}
    )
    assert first.status_code == 200, first.text
    assert first.json()["worklog_definitions"]["particular"]["options"] == [{"name": "extra", "per_unit": False}]
    audit_after_first = _audit_count(db)

    same_with_default_per_unit = client.put(
        f"{BASE}/{cid}/settings", json={"worklog_definitions": _definitions([{"name": "extra"}])}
    )
    same_as_object = client.put(
        f"{BASE}/{cid}/settings",
        json={"worklog_definitions": _definitions([{"name": "extra", "per_unit": False}])},
    )

    assert same_with_default_per_unit.status_code == 200, same_with_default_per_unit.text
    assert same_as_object.status_code == 200, same_as_object.text
    assert _audit_count(db) == audit_after_first

    changed = client.put(
        f"{BASE}/{cid}/settings",
        json={"worklog_definitions": _definitions([{"name": "extra", "per_unit": True}])},
    )

    assert changed.status_code == 200, changed.text
    assert changed.json()["worklog_definitions"]["particular"]["options"] == [{"name": "extra", "per_unit": True}]
    assert _audit_count(db) == audit_after_first + 1


@pytest.mark.parametrize(
    "forbidden_field",
    [
        {"is_active": False},
        {"is_managed": True},
        {"name": "Otro Nombre"},
        {"platform_settings": {"plan": "pro"}},
    ],
)
def test_manager_settings_endpoint_rejects_platform_and_admin_fields(client, world, forbidden_field):
    as_user(client, world.manager, world.company)

    resp = client.put(f"{BASE}/{world.company.id}/settings", json=forbidden_field)

    assert resp.status_code == 422, resp.text


def test_worker_cannot_access_manager_settings_endpoint(client, world):
    as_user(client, world.worker, world.company)

    assert client.get(f"{BASE}/{world.company.id}/settings").status_code == 403
    assert client.put(f"{BASE}/{world.company.id}/settings", json={"settings": {"default_is_gross": True}}).status_code == 403


def test_manager_cannot_manage_settings_of_other_or_suspended_company(client, db, world):
    make_member(db, world.manager, world.other, role="manager")
    as_user(client, world.manager, world.company)
    other_resp = client.put(f"{BASE}/{world.other.id}/settings", json={})
    assert other_resp.status_code == 403
    assert other_resp.json()["detail"] == MSG_SWITCH_COMPANY

    as_user(client, world.manager, world.suspended)
    susp_resp = client.put(f"{BASE}/{world.suspended.id}/settings", json={})
    assert susp_resp.status_code == 403
    assert susp_resp.json()["detail"] == MSG_SUSPENDED


def test_deactivated_shift_type_blocks_new_shifts_but_keeps_existing_and_allows_reactivation(client, db, world):
    cid = world.company.id
    worker_member = (
        db.query(models.CompanyMember).filter_by(user_id=world.worker.id, company_id=cid).one()
    )
    worker_member.rates_config = {"particular": {"base_rate": 30.0, "is_gross": True, "tax_overrides": {}}}
    db.commit()
    existing = make_work_log(db, world.worker, world.company, type="particular", net_amount=28.0)

    # Desactivar tipo particular como manager
    as_user(client, world.manager, world.company)
    deact = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": False}
            }
        },
    )
    assert deact.status_code == 200, deact.text

    # Worker no puede crear nuevos turnos ni en lote con el tipo desactivado
    as_user(client, world.worker, world.company)
    create_resp = client.post(
        "/v2/work-logs",
        json={
            "company_id": str(cid),
            "user_id": str(world.worker.id),
            "type": "particular",
            "start_date": "2026-03-10",
            "end_date": "2026-03-10",
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    assert create_resp.status_code == 400, create_resp.text
    assert "desactivado" in create_resp.json()["detail"].lower()

    # Tampoco un manager puede crear turnos en lote con el tipo desactivado
    as_user(client, world.manager, world.company)
    bulk_resp = client.post(
        "/v2/work-logs/bulk",
        json={
            "company_id": str(cid),
            "user_ids": [str(world.worker.id)],
            "type": "particular",
            "start_date": "2026-03-11",
            "end_date": "2026-03-11",
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    assert bulk_resp.status_code == 400, bulk_resp.text
    assert "desactivado" in bulk_resp.json()["detail"].lower()

    # El turno existente sigue pudiendo editarse sin cambiar de tipo
    as_user(client, world.worker, world.company)
    edit_existing = client.put(
        f"/v2/work-logs/{existing.id}",
        json={"description": "Actualizado tras desactivar tipo"},
    )
    assert edit_existing.status_code == 200, edit_existing.text

    # Reactivar permite volver a crear turnos
    as_user(client, world.manager, world.company)
    react = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True}
            }
        },
    )
    assert react.status_code == 200, react.text

    as_user(client, world.worker, world.company)
    retry = client.post(
        "/v2/work-logs",
        json={
            "company_id": str(cid),
            "user_id": str(world.worker.id),
            "type": "particular",
            "start_date": "2026-03-12",
            "end_date": "2026-03-12",
            "start_time": "10:00:00",
            "end_time": "11:00:00",
        },
    )
    assert retry.status_code == 201, retry.text


def test_delete_shift_type_blocked_with_work_logs_and_cleans_rates_when_unused(client, db, world):
    cid = world.company.id
    company = _fresh(db, cid)
    company.worklog_definitions = {
        "particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True},
        "evento": {"unit": "fixed", "label": "Evento", "options": [], "is_active": True},
    }
    worker_member = db.query(models.CompanyMember).filter_by(user_id=world.worker.id, company_id=cid).one()
    worker_member.rates_config = {
        "particular": {"base_rate": 30.0, "is_gross": True, "tax_overrides": {}},
        "evento": {"base_rate": 100.0, "is_gross": True, "tax_overrides": {}},
    }
    db.commit()
    make_work_log(db, world.worker, company, type="particular", net_amount=28.0)

    as_user(client, world.manager, company)
    usage = client.get(f"{BASE}/{cid}/worklog-definitions/usage")
    assert usage.status_code == 200, usage.text
    assert usage.json() == {
        "particular": {"work_logs_count": 1, "member_rates_count": 2},
        "evento": {"work_logs_count": 0, "member_rates_count": 1},
    }

    # No se puede borrar "particular" porque tiene 1 turno
    blocked = client.put(
        f"{BASE}/{cid}/settings",
        json={"worklog_definitions": {"evento": {"unit": "fixed", "label": "Evento", "options": [], "is_active": True}}},
    )
    assert blocked.status_code == 409, blocked.text

    # Si se puede borrar "evento" (0 turnos) y limpia su tarifa en rates_config del miembro
    cleaned = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "particular": {"unit": "hours", "label": "Particular", "options": [], "is_active": True}
            }
        },
    )
    assert cleaned.status_code == 200, cleaned.text
    db.expire_all()
    refreshed_member = db.query(models.CompanyMember).filter_by(user_id=world.worker.id, company_id=cid).one()
    assert "evento" not in refreshed_member.rates_config
    assert "particular" in refreshed_member.rates_config

    as_user(client, world.pa, company)
    pa_usage = client.get(f"/v2/admin/companies/{cid}/worklog-definitions/usage")
    assert pa_usage.status_code == 200, pa_usage.text
    assert pa_usage.json() == {"particular": {"work_logs_count": 1, "member_rates_count": 2}}


@pytest.mark.parametrize(
    "plan, expected_limits",
    [
        ("pista_verde", {"max_monitors": 10, "max_managers": 1}),
        ("pista_azul", {"max_monitors": 25, "max_managers": 2}),
        ("pista_roja", {"max_monitors": 50, "max_managers": None}),
    ],
)
def test_pa_assigns_commercial_plan_presets_with_auto_limits(client, world, plan, expected_limits):
    as_user(client, world.pa)

    resp = client.put(
        f"/v2/admin/companies/{world.company.id}",
        json={"platform_settings": {"plan": plan}},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["platform_settings"]["plan"] == plan
    assert resp.json()["platform_settings"]["limits"] == expected_limits


def test_pa_assigns_personalizado_plan_with_custom_limits(client, world):
    as_user(client, world.pa)

    resp = client.put(
        f"/v2/admin/companies/{world.company.id}",
        json={"platform_settings": {"plan": "personalizado", "limits": {"max_monitors": 18, "max_managers": 3}}},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["platform_settings"]["plan"] == "personalizado"
    assert resp.json()["platform_settings"]["limits"] == {"max_monitors": 18, "max_managers": 3}


def test_worklog_definition_key_cannot_be_renamed_when_used_by_shifts(client, db, world):
    """R-EMP-40: la clave es inmutable; intentar renombrarla si tiene turnos se rechaza con 409 y conserva la original."""
    cid = world.company.id
    make_work_log(db, world.worker, world.company, type="particular", net_amount=25.0)
    as_user(client, world.manager, world.company)

    rename_attempt = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "clase_privada": {"unit": "hours", "label": "Clase Privada", "options": [], "is_active": True}
            }
        },
    )
    assert rename_attempt.status_code == 409, rename_attempt.text
    assert "particular" in rename_attempt.json()["detail"]
    stored = _fresh(db, cid).worklog_definitions
    assert "particular" in stored
    assert "clase_privada" not in stored

    # Solo editar la etiqueta conservando la misma clave si esta permitido
    label_update = client.put(
        f"{BASE}/{cid}/settings",
        json={
            "worklog_definitions": {
                "particular": {"unit": "hours", "label": "Clase Particular Editada", "options": [], "is_active": True}
            }
        },
    )
    assert label_update.status_code == 200, label_update.text
    assert _fresh(db, cid).worklog_definitions["particular"]["label"] == "Clase Particular Editada"
