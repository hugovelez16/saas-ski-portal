"""Migracion de datos del modulo push_notifications (issue #98, F3 push).

upgrade activa el modulo sembrado inactivo por b7e1a0d10015 y lo suscribe (activo, sin vencimiento) a todas las
empresas existentes; downgrade borra sus suscripciones y lo deja inactivo. Las empresas nuevas quedan suscritas al
crearse (CreateCompanyUseCase, POST /v2/companies) y al sembrar la empresa inicial (backend/seed.py).

La migracion se localiza por el glob `*_push_notifications_module.py` porque su revision aun no esta fijada.
Las pruebas de upgrade/downgrade usan SQL de PostgreSQL y requieren TEST_DATABASE_URL (marca postgres).
El fixture `db` revierte la transaccion al final.
"""

import importlib.util
import secrets
from pathlib import Path

import models
import pytest
import seed
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from tests.factories import as_user, make_company, make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
VERSIONS_DIR = MIGRATIONS_DIR / "versions"
PREVIOUS_REVISION = "b7e1a0d1001e"
MODULE_CODE = "push_notifications"
PA_CLAIMS = {"is_admin": True}


def _migration_path() -> Path:
    matches = sorted(VERSIONS_DIR.glob("*_push_notifications_module.py"))
    assert len(matches) == 1, f"Debe existir una migracion *_push_notifications_module.py en {VERSIONS_DIR}: {matches}"
    return matches[0]


def _load_migration():
    path = _migration_path()
    spec = importlib.util.spec_from_file_location("migration_push_notifications_module", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _push_module(db) -> models.AppModule | None:
    db.expire_all()
    return db.query(models.AppModule).filter_by(code_name=MODULE_CODE).first()


def _ensure_push_module(db) -> models.AppModule:
    """Modulo presente en el catalogo (lo da de alta b7e1a0d10015; en SQLite lo crea el propio test)."""
    module = _push_module(db)
    if module is None:
        module = models.AppModule(code_name=MODULE_CODE, name="Notificaciones push", is_active=True)
        db.add(module)
        db.commit()
        db.refresh(module)
    return module


@pytest.fixture
def _modulo_inactivo(db):
    """Estado real previo a la migracion: push_notifications sembrado inactivo por b7e1a0d10015, sin suscripciones."""
    db.execute(
        text(
            "DELETE FROM module_subscriptions WHERE module_id IN "
            "(SELECT id FROM app_modules WHERE code_name = :code)"
        ),
        {"code": MODULE_CODE},
    )
    filas = db.execute(
        text("UPDATE app_modules SET is_active = false WHERE code_name = :code"), {"code": MODULE_CODE}
    ).rowcount
    assert filas == 1, "b7e1a0d10015 debe haber sembrado push_notifications en app_modules"
    db.flush()


# --- Cadena de revisiones (sin BD) ---


def test_la_migracion_cuelga_de_la_revision_anterior():
    """#98 criterio 4: la migracion depende de b7e1a0d1001e."""
    module = _load_migration()

    assert module.down_revision == PREVIOUS_REVISION


def test_la_migracion_es_el_unico_head_de_alembic():
    """#98 criterio 4: hay un unico head de Alembic, el vigente (#99 push_preferences) (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


# --- Upgrade y downgrade (PostgreSQL) ---


@pytest.mark.postgres
def test_upgrade_activa_el_modulo_sembrado_sin_duplicarlo(db, _modulo_inactivo):
    """#98 criterio 4: upgrade activa push_notifications del catalogo (mismo registro, sin duplicado)."""
    assert _push_module(db).is_active is False
    module_id = _push_module(db).id

    _run(db, "upgrade")

    module = _push_module(db)
    assert module is not None
    assert module.id == module_id
    assert module.is_active is True
    assert db.query(models.AppModule).filter_by(code_name=MODULE_CODE).count() == 1


@pytest.mark.postgres
def test_upgrade_suscribe_a_todas_las_empresas_existentes_como_activas(db, _modulo_inactivo):
    """#98 criterio 4: upgrade suscribe (activo, sin vencimiento) a todas las empresas existentes, tambien a las
    suspendidas."""
    activa = make_company(db, name="Escuela Activa")
    suspendida = make_company(db, name="Escuela Suspendida", is_active=False)

    _run(db, "upgrade")

    module = _push_module(db)
    db.expire_all()
    subs = db.query(models.ModuleSubscription).filter_by(module_id=module.id).all()
    assert {s.company_id for s in subs} == {c.id for c in db.query(models.Company).all()}
    assert {activa.id, suspendida.id} <= {s.company_id for s in subs}
    assert all(s.status == models.SubscriptionStatus.active for s in subs)
    assert all(s.expires_at is None for s in subs)


@pytest.mark.postgres
def test_upgrade_no_duplica_la_suscripcion_trial_previa(db, _modulo_inactivo):
    """#98 criterio 4: una empresa con suscripcion trial previa al modulo conserva una sola suscripcion (la trial)."""
    company = make_company(db, name="Escuela Con Trial")
    module = _push_module(db)
    db.add(models.ModuleSubscription(module_id=module.id, company_id=company.id, status=models.SubscriptionStatus.trial))
    db.flush()

    _run(db, "upgrade")

    db.expire_all()
    subs = db.query(models.ModuleSubscription).filter_by(module_id=module.id, company_id=company.id).all()
    assert len(subs) == 1
    assert subs[0].status == models.SubscriptionStatus.trial


@pytest.mark.postgres
def test_downgrade_borra_suscripciones_y_deja_el_modulo_inactivo(db, _modulo_inactivo):
    """#98 criterio 4: downgrade vuelve al estado previo (modulo inactivo, sin suscripciones) y no borra empresas ni
    el modulo del catalogo (lo retira b7e1a0d10015)."""
    company = make_company(db, name="Escuela Downgrade")
    _run(db, "upgrade")
    module_id = _push_module(db).id
    assert db.query(models.ModuleSubscription).filter_by(module_id=module_id).count() >= 1

    _run(db, "downgrade")

    module = _push_module(db)
    assert module is not None
    assert module.id == module_id
    assert module.is_active is False
    assert db.query(models.ModuleSubscription).filter_by(module_id=module_id).count() == 0
    assert db.query(models.Company).filter_by(id=company.id).count() == 1


# --- Empresas nuevas (CreateCompanyUseCase y sembrado) ---


def test_empresa_creada_por_el_pa_queda_suscrita_a_push_notifications(client, db):
    """#98 criterio 4: CreateCompanyUseCase (POST /v2/companies) deja la empresa nueva con suscripcion activa."""
    module = _ensure_push_module(db)
    pa = make_user(db, role="admin")
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.post("/v2/companies", json={"name": "Nueva Escuela Push", "tax_config": {}})

    assert resp.status_code == 201, resp.text
    company_id = resp.json()["id"]
    db.expire_all()
    sub = (
        db.query(models.ModuleSubscription)
        .filter_by(module_id=module.id, company_id=company_id)
        .one_or_none()
    )
    assert sub is not None, "la empresa nueva no tiene suscripcion a push_notifications"
    assert sub.status == models.SubscriptionStatus.active


def test_sembrado_suscribe_la_empresa_inicial_a_push_notifications(db, monkeypatch):
    """#98 criterio 4: el sembrado (seed.py) deja la empresa inicial con suscripcion activa a push_notifications."""
    module = _ensure_push_module(db)
    admin_email = f"seed-push-{secrets.token_hex(4)}@test.com"
    company_name = f"Escuela Sembrada {secrets.token_hex(3)}"
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", admin_email)
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", secrets.token_urlsafe(16))
    monkeypatch.setenv("INITIAL_COMPANY_NAME", company_name)
    db.query(models.User).filter(models.User.role == models.UserRole.admin).update({"role": models.UserRole.user})
    db.flush()

    assert seed.seed_initial_data(db) is True

    company = db.query(models.Company).filter_by(name=company_name).one()
    sub = db.query(models.ModuleSubscription).filter_by(module_id=module.id, company_id=company.id).one_or_none()
    assert sub is not None, "la empresa sembrada no tiene suscripcion a push_notifications"
    assert sub.status == models.SubscriptionStatus.active
