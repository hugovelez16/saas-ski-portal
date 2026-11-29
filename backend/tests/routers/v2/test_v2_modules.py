"""Pruebas HTTP de modulos en la API v2: `/v2/modules` y `/v2/admin/modules...` (#229).

Reglas: R-MOD-01 (code_name unico), R-MOD-02 (solo el PA crea y edita modulos), R-MOD-06 (catalogo activo para
cualquier usuario verificado; los inactivos solo los ve el PA), R-MOD-08 (solo el PA crea suscripciones).
Cuerpos y respuestas en snake_case (ADR-0008).
"""

import uuid

import models

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}


def _module(db, *, is_active: bool = True) -> models.AppModule:
    module = models.AppModule(code_name=f"mod_{uuid.uuid4().hex[:6]}", name="Modulo", is_active=is_active)
    db.add(module)
    db.commit()
    db.refresh(module)
    return module


def test_worker_lists_only_active_modules_even_with_include_inactive(client, db):
    """R-MOD-06: include_inactive solo vale para el PA; un worker no ve modulos inactivos."""
    active = _module(db, is_active=True)
    inactive = _module(db, is_active=False)
    worker = make_user(db)
    as_user(client, worker)

    resp = client.get("/v2/modules", params={"include_inactive": "true"})

    assert resp.status_code == 200, resp.text
    codes = {item["code_name"] for item in resp.json()}
    assert active.code_name in codes
    assert inactive.code_name not in codes


def test_platform_admin_sees_inactive_modules_with_include_inactive(client, db):
    """R-MOD-06: el PA actuando ve tambien los modulos inactivos al pedir include_inactive=true."""
    active = _module(db, is_active=True)
    inactive = _module(db, is_active=False)
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.get("/v2/modules", params={"include_inactive": "true"})

    assert resp.status_code == 200, resp.text
    codes = {item["code_name"] for item in resp.json()}
    assert {active.code_name, inactive.code_name} <= codes


def test_create_module_with_duplicated_code_name_is_400(client, db):
    """R-MOD-01: crear un modulo con un code_name existente responde 400."""
    existing = _module(db)
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.post(
        "/v2/admin/modules",
        json={"code_name": existing.code_name, "name": "Otro nombre"},
    )

    assert resp.status_code == 400, resp.text
    assert resp.json()["detail"] == f"Ya existe un módulo con el código '{existing.code_name}'."


def test_update_unknown_module_is_404(client, db):
    """R-MOD-02: editar un modulo inexistente responde 404."""
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.put(f"/v2/admin/modules/{uuid.uuid4()}", json={"name": "Nuevo"})

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Módulo no encontrado."


def test_update_unknown_subscription_is_404(client, db):
    """R-MOD-08: cambiar una suscripcion inexistente responde 404."""
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.put(f"/v2/admin/modules/subscriptions/{uuid.uuid4()}", json={"status": "cancelled"})

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Suscripción no encontrada."


def test_manager_cannot_create_subscription_is_403(client, db):
    """R-MOD-08: el manager recibe 403 al crear una suscripcion; solo la crea el PA."""
    module = _module(db)
    company = make_company(db)
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    as_user(client, manager, company, claims={"role": "manager"})

    resp = client.post(
        "/v2/admin/modules/subscriptions",
        json={"module_id": str(module.id), "company_id": str(company.id), "status": "active"},
    )

    assert resp.status_code == 403, resp.text
    assert db.query(models.ModuleSubscription).filter_by(module_id=module.id).count() == 0
