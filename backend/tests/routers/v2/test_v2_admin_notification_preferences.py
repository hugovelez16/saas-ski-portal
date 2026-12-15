"""Preferencias de avisos del PA en la API v2 (issue #467, seccion 5), y repositorio SQLAlchemy sobre SQLite.

Rutas: GET y PUT /v2/admin/notification-preferences/me. Solo el PA actuando; el usuario sale del token.

Reglas: R-ACC-26 y R-ACC-37 (el PA opera sin empresa activa ni membresias, por eso sus preferencias no van en
push_preferences), R-ACC-105 (preferencias de avisos del PA), #467 seccion 5 (cuerpo sin user_id ni campos extra -> 422; horas de silencio invalidas -> 422; GET sin fila
devuelve defaults sin crearla), R-EMP-45 (lectura y escritura de administracion solo para el PA: manager y worker
reciben 403), R-ACC-47 (en "ver como" el PA no actua como PA: 403), R-ACC-66 (en suplantacion no hay escrituras:
403), 401 sin autenticar. La suplantacion y "ver como" se prueban con los mismos claims que el resto de tests v2.
"""

import uuid

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

BASE = "/v2/admin/notification-preferences/me"
DEFAULTS = {
    "push_enabled": False,
    "push_support_reports": True,
    "push_registrations": True,
    "push_operational_alerts": True,
    "email_support_reports": True,
    "email_operational_alerts": True,
    "quiet_hours": None,
    "consent_at": None,
    "consent_revoked_at": None,
}
QUIET_HOURS = {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid"}
VIEW_AS_WORKER = {"view_as": "worker"}


def _payload(**overrides) -> dict:
    payload = {
        "push_enabled": True,
        "push_support_reports": True,
        "push_registrations": False,
        "push_operational_alerts": True,
        "email_support_reports": True,
        "email_operational_alerts": False,
        "quiet_hours": QUIET_HOURS,
    }
    payload.update(overrides)
    return payload


def _rows(db, user_id) -> list:
    db.expire_all()
    return db.query(models.AdminNotificationPreferences).filter_by(user_id=user_id).all()


@pytest.fixture
def world(db):
    """PA, otro administrador (para la suplantacion), y una empresa con manager y worker."""
    pa = make_user(db, role="admin")
    other_admin = make_user(db, role="admin")
    company = make_company(db, name="Escuela Norte")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    return {"pa": pa, "other_admin": other_admin, "company": company, "manager": manager, "worker": worker}


# --- Lectura ---


def test_get_devuelve_los_defaults_del_pa_y_no_crea_fila(client, db, world):
    """#467 seccion 5: GET sin fila devuelve push apagado, el resto activo y no crea la fila."""
    as_user(client, world["pa"])

    resp = client.get(BASE)

    assert resp.status_code == 200, resp.text
    assert resp.json() == DEFAULTS
    assert _rows(db, world["pa"].id) == []


# --- Escritura ---


def test_put_guarda_y_el_get_posterior_devuelve_lo_guardado(client, db, world):
    """R-ACC-26, R-ACC-37, R-ACC-105 / #467 seccion 5: el PA, sin empresa activa (token sin `cid`), guarda sus
    preferencias en admin_notification_preferences y no en push_preferences; el GET posterior devuelve lo mismo."""
    as_user(client, world["pa"])

    put = client.put(BASE, json=_payload())

    assert put.status_code == 200, put.text
    assert put.json()["push_enabled"] is True
    assert put.json()["push_registrations"] is False
    assert put.json()["quiet_hours"] == QUIET_HOURS
    get = client.get(BASE)
    assert get.status_code == 200, get.text
    assert get.json() == put.json()
    assert len(_rows(db, world["pa"].id)) == 1
    assert db.query(models.PushPreferences).filter(models.PushPreferences.user_id == world["pa"].id).count() == 0


def test_put_activa_consent_at_al_encender_push(client, db, world):
    """#467 seccion 3.3 / #99: encender el push desde defaults fija consent_at y deja consent_revoked_at vacio."""
    as_user(client, world["pa"])

    resp = client.put(BASE, json=_payload(push_enabled=True))

    assert resp.status_code == 200, resp.text
    assert resp.json()["consent_at"] is not None
    assert resp.json()["consent_revoked_at"] is None


# --- Validacion (422) ---


@pytest.mark.parametrize(
    "extra",
    [{"user_id": str(uuid.uuid4())}, {"is_admin": True}, {"company_id": str(uuid.uuid4())}],
    ids=["user_id", "campo-admin", "company_id"],
)
def test_put_con_campos_extra_responde_422(client, db, world, extra):
    """#467 seccion 5: el cuerpo no admite user_id ni campos extra (el usuario sale del token) -> 422."""
    as_user(client, world["pa"])

    resp = client.put(BASE, json=_payload(**extra))

    assert resp.status_code == 422, resp.text
    assert _rows(db, world["pa"].id) == []


def test_put_sin_un_booleano_obligatorio_responde_422(client, db, world):
    """#467 seccion 5: los seis booleanos son obligatorios en el PUT -> 422 si falta uno."""
    as_user(client, world["pa"])
    payload = _payload()
    del payload["email_operational_alerts"]

    resp = client.put(BASE, json=payload)

    assert resp.status_code == 422, resp.text
    assert _rows(db, world["pa"].id) == []


@pytest.mark.parametrize(
    "quiet_hours",
    [
        {"start": "25:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "23:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00", "timezone": "Mars/Olympus"},
    ],
    ids=["hora-invalida", "inicio-igual-fin", "zona-desconocida"],
)
def test_quiet_hours_invalidas_responden_422(client, db, world, quiet_hours):
    """#467 seccion 5 / #99: horas de silencio mal formadas -> 422 y no se guarda nada."""
    as_user(client, world["pa"])

    resp = client.put(BASE, json=_payload(quiet_hours=quiet_hours))

    assert resp.status_code == 422, resp.text
    assert _rows(db, world["pa"].id) == []


# --- Autorizacion ---


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
@pytest.mark.parametrize("role", ["manager", "worker"])
def test_manager_y_worker_reciben_403(client, db, world, role, method):
    """R-EMP-45 / #467 seccion 5: manager y worker no leen ni escriben preferencias de avisos de plataforma."""
    user = world[role]
    as_user(client, user, world["company"])

    if method == "get":
        resp = client.get(BASE)
    else:
        resp = client.put(BASE, json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, user.id) == []


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_pa_en_ver_como_recibe_403(client, db, world, method):
    """R-ACC-47 / #467 seccion 5: el PA en modo "ver como" no actua como PA: GET y PUT responden 403."""
    # Sin empresa en el token "ver como" se ignora (R-ACC-37): el modo exige `cid`.
    as_user(client, world["pa"], world["company"], claims=VIEW_AS_WORKER)

    if method == "get":
        resp = client.get(BASE)
    else:
        resp = client.put(BASE, json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, world["pa"].id) == []


def test_escritura_con_token_de_suplantacion_recibe_403(client, db, world):
    """R-ACC-66 / #467 seccion 5: con token de suplantacion el PUT responde 403 y no guarda nada."""
    as_user(
        client,
        world["pa"],
        scope="impersonated",
        claims={"admin_user_id": str(world["other_admin"].id)},
    )

    resp = client.put(BASE, json=_payload())

    assert resp.status_code == 403, resp.text
    assert _rows(db, world["pa"].id) == []


def test_sin_autenticar_recibe_401(client, db, world):
    """#467 seccion 5: sin token, GET y PUT responden 401 y no guardan nada."""
    client.cookies.clear()

    get = client.get(BASE)
    put = client.put(BASE, json=_payload())

    assert get.status_code == 401, get.text
    assert put.status_code == 401, put.text
    assert _rows(db, world["pa"].id) == []


# --- Repositorio SQLAlchemy (SQLite) ---


async def test_repositorio_get_sin_fila_devuelve_none(db, world):
    """#467 seccion 4: el repositorio devuelve None si el PA no tiene fila de preferencias."""
    from src.push.infrastructure.admin_notification_preferences_repository import (
        SqlAlchemyAdminNotificationPreferencesRepository,
    )

    repo = SqlAlchemyAdminNotificationPreferencesRepository(db)

    assert await repo.get(str(world["pa"].id)) is None


async def test_repositorio_save_hace_upsert_por_user_id(db, world):
    """#467 seccion 4: guardar dos veces para el mismo user_id deja una sola fila con el ultimo valor."""
    from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
    from src.push.infrastructure.admin_notification_preferences_repository import (
        SqlAlchemyAdminNotificationPreferencesRepository,
    )

    repo = SqlAlchemyAdminNotificationPreferencesRepository(db)
    user_id = str(world["pa"].id)

    await repo.save(AdminNotificationPreferences(user_id=user_id, push_enabled=True))
    saved = await repo.save(
        AdminNotificationPreferences(user_id=user_id, push_enabled=False, push_support_reports=False)
    )

    assert len(_rows(db, world["pa"].id)) == 1
    assert saved.push_enabled is False
    loaded = await repo.get(user_id)
    assert loaded is not None
    assert loaded.push_enabled is False
    assert loaded.push_support_reports is False
