"""
Pruebas HTTP de la politica de acceso a empresas (PR-03): modo "ver como", aislamiento entre
empresas, empresa suspendida, efecto inmediato de cambios de membresia, Redis caido, rol y
platform admin leidos de BD, caducidad de token y limites de paginacion.

Los tokens llevan los mismos claims que emite `auth.generate_user_tokens` (`is_admin`, `role`, `cid`),
para que los fallos reflejen la politica y no tokens incompletos.

Los casos marcados con `# PR-03:` describen un comportamiento que cambia respecto al codigo actual.
Los tests que usan la funcion SQL `get_billing_summary` llevan el marcador `postgres`.
"""

import uuid

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_token, make_user, make_work_log

MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_SUSPENDED = "Empresa inactiva o suspendida"
MSG_SWITCH_COMPANY = "Cambia a esta empresa para gestionarla"
MSG_FORBIDDEN = "No tienes permisos para esta accion"
MSG_VIEW_AS_READONLY_FRAGMENT = "solo lectura"

PA_CLAIMS = {"is_admin": True}
MANAGER_CLAIMS = {"role": "manager"}
WORKER_CLAIMS = {"role": "worker"}


def _work_log_body(user, company):
    return {
        "type": "particular",
        "start_date": "2026-01-10",
        "end_date": "2026-01-10",
        "start_time": "09:00:00",
        "end_time": "11:00:00",
        "net_amount": 40.0,
        "user_id": str(user.id),
        "company_id": str(company.id),
    }


# --- Modo "ver como" (view_as) del platform admin ---


def test_view_as_worker_pa_cannot_create_work_log_with_read_only_message(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "worker"})

    resp = client.post("/v2/work-logs", json=_work_log_body(worker, company))

    # PR-03: los metodos no seguros se rechazan en modo "ver como" con MSG_VIEW_AS_READONLY.
    assert resp.status_code == 403, resp.text
    assert MSG_VIEW_AS_READONLY_FRAGMENT in resp.json()["detail"]


def test_view_as_worker_pa_cannot_list_users(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "worker"})

    resp = client.get("/v2/admin/users")

    # PR-03: GET /v2/admin/users es solo PA; con "ver como" activo se rechaza (require_platform_admin).
    assert resp.status_code == 403, resp.text


def test_view_as_pa_can_switch_scope(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "worker"})

    resp = client.post("/v2/auth/switch-scope", json={})

    assert resp.status_code == 200, resp.text


def test_view_as_pa_can_logout(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "worker"})

    resp = client.post("/v2/auth/logout")

    assert resp.status_code == 200, resp.text


def test_view_as_manager_pa_can_read_dashboard_summary(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "manager"})

    resp = client.get(f"/v2/companies/{company.id}/dashboard-summary")

    assert resp.status_code == 200, resp.text


@pytest.mark.postgres
def test_view_as_manager_pa_can_read_billing_summary(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "manager"})

    resp = client.get(
        "/v2/work-logs/billing-summary",
        params={"company_id": str(company.id), "start_date": "2026-01-01", "end_date": "2026-01-31"},
    )

    assert resp.status_code == 200, resp.text


def test_view_as_manager_pa_cannot_create_work_log(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "manager"})

    resp = client.post("/v2/work-logs", json=_work_log_body(worker, company))

    assert resp.status_code == 403, resp.text
    assert MSG_VIEW_AS_READONLY_FRAGMENT in resp.json()["detail"]


def test_view_as_manager_pa_cannot_delete_work_log(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    work_log = make_work_log(db, worker, company)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "manager"})

    resp = client.delete(f"/v2/work-logs/{work_log.id}")

    assert resp.status_code == 403, resp.text
    assert db.query(models.WorkLog).filter_by(id=work_log.id).count() == 1


def test_view_as_claim_ignored_for_non_platform_admin_manager_can_write(client, db):
    company = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company, claims={**MANAGER_CLAIMS, "view_as": "worker"})

    resp = client.post("/v2/work-logs", json=_work_log_body(manager, company))

    assert resp.status_code == 201, resp.text


def test_users_me_reports_view_as_worker_as_read_only(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "worker"})

    resp = client.get("/v2/me")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    # PR-03: /v2/me expone el modo "ver como" (campos nuevos en UserOut).
    assert body["view_as"] == "worker"
    assert body["is_read_only_view"] is True
    assert body["active_role"] == "worker"
    assert body["is_platform_admin"] is True


def test_users_me_pa_without_view_as_has_null_active_role(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = client.get("/v2/me")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    # PR-03: PA con cid y sin view_as no tiene rol activo.
    assert body["active_role"] is None
    assert body["is_platform_admin"] is True


# --- Aislamiento entre empresas (Q1) ---


def test_manager_of_a_cannot_read_dashboard_of_b(client, db):
    company_a = make_company(db)
    company_b = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company_a, role="manager")
    as_user(client, manager, company_a, claims=MANAGER_CLAIMS)

    resp = client.get(f"/v2/companies/{company_b.id}/dashboard-summary")

    # PR-03: 403 con MSG_NO_ACCESS para empresa ajena (P-5); hoy el mensaje es otro.
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS


def test_manager_of_a_cannot_read_billing_summary_of_b(client, db):
    company_a = make_company(db)
    company_b = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company_a, role="manager")
    as_user(client, manager, company_a, claims=MANAGER_CLAIMS)

    resp = client.get(
        "/v2/work-logs/billing-summary",
        params={"company_id": str(company_b.id), "start_date": "2026-01-01", "end_date": "2026-01-31"},
    )

    assert resp.status_code == 403, resp.text


def test_worker_of_a_cannot_list_work_logs_of_b(client, db):
    company_a = make_company(db)
    company_b = make_company(db)
    worker_a = make_user(db)
    make_member(db, worker_a, company_a, role="worker")
    worker_b = make_user(db)
    make_member(db, worker_b, company_b, role="worker")
    make_work_log(db, worker_b, company_b)
    as_user(client, worker_a, company_a, claims=WORKER_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(company_b.id)})

    # PR-03: sin membresia activa en B, el worker recibe 403 y no ve turnos de B.
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS


def test_pa_gets_404_for_nonexistent_company(client, db):
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get(f"/companies/{uuid.uuid4()}")

    assert resp.status_code == 404, resp.text


# --- Empresa suspendida ---


def test_suspended_company_blocks_worker_work_logs_listing(client, db):
    company = make_company(db, is_active=False)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(company.id)})

    # PR-03: empresa suspendida bloquea el listado de turnos para no-PA.
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


@pytest.mark.postgres
def test_suspended_company_blocks_manager_billing_summary(client, db):
    company = make_company(db, is_active=False)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.get(
        "/v2/work-logs/billing-summary",
        params={"company_id": str(company.id), "start_date": "2026-01-01", "end_date": "2026-01-31"},
    )

    # PR-03: empresa suspendida bloquea billing para no-PA.
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


def test_suspended_company_blocks_manager_dashboard_summary(client, db):
    company = make_company(db, is_active=False)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.get(f"/v2/companies/{company.id}/dashboard-summary")

    # PR-03: empresa suspendida bloquea el dashboard para no-PA.
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SUSPENDED


def test_suspended_company_still_readable_by_pa_work_logs(client, db):
    company = make_company(db, is_active=False)
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(company.id)})

    assert resp.status_code == 200, resp.text


def test_suspended_company_still_readable_by_pa_dashboard_summary(client, db):
    company = make_company(db, is_active=False)
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = client.get(f"/v2/companies/{company.id}/dashboard-summary")

    assert resp.status_code == 200, resp.text


@pytest.mark.postgres
def test_suspended_company_still_readable_by_pa_billing_summary(client, db):
    company = make_company(db, is_active=False)
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = client.get(
        "/v2/work-logs/billing-summary",
        params={"company_id": str(company.id), "start_date": "2026-01-01", "end_date": "2026-01-31"},
    )

    assert resp.status_code == 200, resp.text


def _create_company_module(db, company, code_name):
    module = models.AppModule(code_name=code_name, name="Modulo de prueba", is_active=True)
    db.add(module)
    db.flush()
    subscription = models.ModuleSubscription(
        module_id=module.id,
        company_id=company.id,
        status=models.SubscriptionStatus.active,
    )
    db.add(subscription)
    db.commit()
    return module


def test_modules_me_returns_company_module_when_company_active(client, db):
    # Control: con la empresa activa el modulo de empresa aparece; valida el propio setup.
    company = make_company(db, is_active=True)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    module = _create_company_module(db, company, f"mod_activa_{uuid.uuid4().hex[:6]}")
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = client.get("/v2/modules/me", params={"company_id": str(company.id)})

    assert resp.status_code == 200, resp.text
    assert module.code_name in [m["code_name"] for m in resp.json()]


def test_suspended_company_hides_company_module_from_worker_modules_me(client, db):
    company = make_company(db, is_active=False)
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    module = _create_company_module(db, company, f"mod_suspendida_{uuid.uuid4().hex[:6]}")
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = client.get("/v2/modules/me", params={"company_id": str(company.id)})

    # PR-03: una empresa suspendida no aporta sus suscripciones de empresa a los no-PA.
    assert resp.status_code == 200, resp.text
    assert module.code_name not in [m["code_name"] for m in resp.json()]


# --- Platform admin y rol leidos de BD (P4, P-3) ---


def test_pa_from_database_ignores_is_admin_false_claim(client, db):
    pa = make_user(db, role="admin")
    as_user(client, pa, claims={"is_admin": False})

    resp = client.get("/v2/admin/users")

    # PR-03: el PA se decide por users.role en BD; el claim is_admin se ignora.
    assert resp.status_code == 200, resp.text


def test_non_pa_with_is_admin_true_claim_is_not_pa(client, db):
    user = make_user(db, role="user")
    as_user(client, user, claims={"is_admin": True})

    resp = client.get("/v2/admin/users")

    # PR-03: un usuario sin role admin en BD no es PA aunque el token diga is_admin.
    assert resp.status_code == 403, resp.text


# --- Caducidad de token ---


def test_expired_token_returns_401(client, db):
    user = make_user(db)
    token = make_token(user, expires_minutes=-1)
    client.cookies.clear()
    client.cookies.set("access_token", token)

    resp = client.get("/v2/me")

    assert resp.status_code == 401, resp.text


# --- Limites de paginacion en GET /v2/work-logs (tope de limit 2000 desde PR-08) ---


def test_work_logs_negative_skip_returns_422(client, db):
    user = make_user(db)
    as_user(client, user)

    resp = client.get("/v2/work-logs", params={"skip": -1})

    assert resp.status_code == 422, resp.text


def test_work_logs_zero_limit_returns_422(client, db):
    user = make_user(db)
    as_user(client, user)

    resp = client.get("/v2/work-logs", params={"limit": 0})

    assert resp.status_code == 422, resp.text


def test_work_logs_limit_above_cap_returns_422(client, db):
    """Tope de limit (2000) aplicado en PR-08 [P-12]."""
    user = make_user(db)
    as_user(client, user)

    resp = client.get("/v2/work-logs", params={"limit": 5000})

    assert resp.status_code == 422, resp.text


# --- Cambio de empresa obligatorio: no PA miembro de A y B con token cid=B ---


def _member_of_a_and_b(db, role):
    """Usuario no PA con membresia activa del mismo rol en las empresas A y B."""
    company_a = make_company(db)
    company_b = make_company(db)
    user = make_user(db)
    make_member(db, user, company_a, role=role)
    make_member(db, user, company_b, role=role)
    return user, company_a, company_b


def _other_member(db, company, role="worker"):
    other = make_user(db)
    make_member(db, other, company, role=role)
    return other


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_b_cannot_list_work_logs_of_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    make_work_log(db, user, company_a)
    as_user(client, user, company_b, claims={"role": role})

    resp = client.get("/v2/work-logs", params={"company_id": str(company_a.id)})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_b_cannot_create_work_log_in_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    as_user(client, user, company_b, claims={"role": role})

    resp = client.post("/v2/work-logs", json=_work_log_body(user, company_a))

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY
    assert db.query(models.WorkLog).filter_by(company_id=company_a.id).count() == 0


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_b_cannot_update_work_log_of_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    other = _other_member(db, company_a)
    work_log = make_work_log(db, other, company_a)
    as_user(client, user, company_b, claims={"role": role})

    resp = client.put(f"/v2/work-logs/{work_log.id}", json=_work_log_body(other, company_a))

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY
    db.refresh(work_log)
    assert work_log.net_amount == 40.0


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_b_cannot_delete_work_log_of_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    other = _other_member(db, company_a)
    work_log = make_work_log(db, other, company_a)
    as_user(client, user, company_b, claims={"role": role})

    resp = client.delete(f"/v2/work-logs/{work_log.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY
    assert db.query(models.WorkLog).filter_by(id=work_log.id).count() == 1


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_b_cannot_read_modules_of_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    as_user(client, user, company_b, claims={"role": role})

    resp = client.get("/v2/modules/me", params={"company_id": str(company_a.id)})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY


@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_and_b_with_token_a_reads_company_a(client, db, role):
    user, company_a, company_b = _member_of_a_and_b(db, role)
    make_work_log(db, user, company_a)
    as_user(client, user, company_a, claims={"role": role})

    assert client.get("/v2/work-logs", params={"company_id": str(company_a.id)}).status_code == 200
    assert client.get(f"/v2/companies/{company_a.id}").status_code == 200


def test_manager_of_a_and_b_with_token_a_can_write_company_a(client, db):
    user, company_a, company_b = _member_of_a_and_b(db, "manager")
    other = _other_member(db, company_a)
    work_log = make_work_log(db, other, company_a)
    as_user(client, user, company_a, claims=MANAGER_CLAIMS)

    assert client.post("/v2/work-logs", json=_work_log_body(user, company_a)).status_code == 201
    assert client.put(f"/v2/work-logs/{work_log.id}", json=_work_log_body(other, company_a)).status_code == 200
    # R-MEM-10/11 (#139): el manager desactiva workers de su empresa activa; no cambia roles (403) ni managers (403).
    status_resp = client.put(f"/v2/companies/{company_a.id}/members/{other.id}/status", json={"is_active": False})
    assert status_resp.status_code == 200, status_resp.text
    member = db.query(models.CompanyMember).filter_by(user_id=other.id, company_id=company_a.id).one()
    assert member.is_active is False
    role_resp = client.put(f"/v2/companies/{company_a.id}/members/{other.id}/role", json={"role": "manager"})
    assert role_resp.status_code == 403, role_resp.text
    assert role_resp.json()["detail"] == MSG_FORBIDDEN
    # Escritura de membresia que el manager si tiene: tarifas de un miembro de su empresa gestionada.
    rates_resp = client.put(
        f"/v2/companies/{company_a.id}/members/{other.id}/rates",
        json={"rates_config": {"particular": {"base_rate": 20.0}}},
    )
    assert rates_resp.status_code == 200, rates_resp.text
    assert client.delete(f"/v2/work-logs/{work_log.id}").status_code == 200


def test_worker_of_a_and_b_with_token_a_can_create_own_work_log_in_a(client, db):
    user, company_a, company_b = _member_of_a_and_b(db, "worker")
    as_user(client, user, company_a, claims=WORKER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_work_log_body(user, company_a))

    assert resp.status_code == 201, resp.text


def test_manager_of_a_and_b_with_token_b_lists_only_b_work_logs_without_company_id(client, db):
    user, company_a, company_b = _member_of_a_and_b(db, "manager")
    other_a = _other_member(db, company_a)
    log_a = make_work_log(db, other_a, company_a)
    log_b = make_work_log(db, user, company_b)
    as_user(client, user, company_b, claims=MANAGER_CLAIMS)

    resp = client.get("/v2/work-logs")

    assert resp.status_code == 200, resp.text
    ids = {item["id"] for item in resp.json()}
    assert str(log_b.id) in ids
    assert str(log_a.id) not in ids
    assert {item["company_id"] for item in resp.json()} == {str(company_b.id)}


def test_pa_with_token_b_accesses_company_a(client, db):
    pa = make_user(db, role="admin")
    company_a = make_company(db)
    company_b = make_company(db)
    other_a = _other_member(db, company_a)
    log_a = make_work_log(db, other_a, company_a)
    as_user(client, pa, company_b, claims=PA_CLAIMS)

    resp = client.get("/v2/work-logs", params={"company_id": str(company_a.id)})

    assert resp.status_code == 200, resp.text
    assert str(log_a.id) in {item["id"] for item in resp.json()}
    assert client.get(f"/v2/companies/{company_a.id}").status_code == 200
