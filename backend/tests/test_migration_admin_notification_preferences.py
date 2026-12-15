"""Migracion 0a0005026760 (admin_notification_preferences y company_id nullable, issue #467).

La revision se carga por ruta fija. Las pruebas de upgrade/downgrade requieren PostgreSQL real (TEST_DATABASE_URL):
el fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de Alembic y
de la revision anterior no necesita BD.
"""

import importlib.util
import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from tests.factories import make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "0a0005026760_admin_notification_preferences.py"
EXPECTED_REVISION = "0a0005026760"
EXPECTED_DOWN_REVISION = "7b2e4f1a8c31"
EXPECTED_COLUMNS = {
    "user_id",
    "push_enabled",
    "push_support_reports",
    "push_registrations",
    "push_operational_alerts",
    "email_support_reports",
    "email_operational_alerts",
    "quiet_hours",
    "consent_at",
    "consent_revoked_at",
    "updated_at",
}
FALSE_DEFAULT_COLUMNS = {"push_enabled"}
TRUE_DEFAULT_COLUMNS = {
    "push_support_reports",
    "push_registrations",
    "push_operational_alerts",
    "email_support_reports",
    "email_operational_alerts",
}


def _load_migration():
    spec = importlib.util.spec_from_file_location(f"migration_{EXPECTED_REVISION}", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _table_exists(db, table: str) -> bool:
    return bool(
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"), {"t": table}).first()
    )


def _columns(db, table: str) -> dict[str, dict]:
    rows = db.execute(
        text(
            "SELECT column_name, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = :t"
        ),
        {"t": table},
    ).all()
    return {row[0]: {"nullable": row[1] == "YES", "default": row[2]} for row in rows}


def _insert_platform_event(db, user_id) -> None:
    db.execute(
        text(
            "INSERT INTO notification_events (id, company_id, kind, target_user_id, title, body, url, created_at, "
            "status, attempts) VALUES (:id, NULL, 'pa_verification_email_failed', :user_id, 'Aviso', 'Cuerpo', "
            "'/admin/users', now(), 'pendiente', 0)"
        ),
        {"id": str(uuid.uuid4()), "user_id": str(user_id)},
    )


def _platform_event_count(db) -> int:
    return db.execute(text("SELECT count(*) FROM notification_events WHERE company_id IS NULL")).scalar()


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin admin_notification_preferences y con notification_events.company_id obligatorio."""
    db.execute(text("DROP TABLE IF EXISTS admin_notification_preferences"))
    db.execute(text("ALTER TABLE notification_events ALTER COLUMN company_id SET NOT NULL"))


def test_la_migracion_apunta_a_la_revision_7b2e4f1a8c31():
    """#467 migracion: la nueva revision depende de 7b2e4f1a8c31 (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION


def test_unico_head_de_alembic_es_la_nueva_migracion():
    """#467 migracion: hay un unico head de Alembic y es 0a0005026760 (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == [EXPECTED_REVISION]


@pytest.mark.postgres
def test_upgrade_crea_la_tabla_con_columnas_y_defaults_del_contrato(db, _pre_migration_schema):
    """#467 migracion: upgrade crea admin_notification_preferences con sus columnas y defaults."""
    assert not _table_exists(db, "admin_notification_preferences")

    _run(db, "upgrade")

    assert _table_exists(db, "admin_notification_preferences")
    columns = _columns(db, "admin_notification_preferences")
    assert set(columns) == EXPECTED_COLUMNS
    for name in FALSE_DEFAULT_COLUMNS:
        assert columns[name]["default"] is not None and "false" in columns[name]["default"]
    for name in TRUE_DEFAULT_COLUMNS:
        assert columns[name]["default"] is not None and "true" in columns[name]["default"]


@pytest.mark.postgres
def test_upgrade_deja_company_id_de_notification_events_nullable(db, _pre_migration_schema):
    """#467 migracion: upgrade vuelve notification_events.company_id nullable (NULL = aviso de plataforma)."""
    assert _columns(db, "notification_events")["company_id"]["nullable"] is False

    _run(db, "upgrade")

    assert _columns(db, "notification_events")["company_id"]["nullable"] is True


@pytest.mark.postgres
def test_tras_upgrade_se_puede_insertar_un_aviso_sin_empresa(db, _pre_migration_schema):
    """#467 migracion: tras upgrade un aviso de plataforma con company_id NULL se inserta sin error."""
    admin = make_user(db, role="admin")
    _run(db, "upgrade")

    _insert_platform_event(db, admin.id)

    assert _platform_event_count(db) == 1


@pytest.mark.postgres
def test_downgrade_borra_avisos_de_plataforma_restaura_not_null_y_elimina_la_tabla(db, _pre_migration_schema):
    """#467 migracion: downgrade borra los avisos con company_id NULL, vuelve a NOT NULL y elimina la tabla."""
    admin = make_user(db, role="admin")
    _run(db, "upgrade")
    _insert_platform_event(db, admin.id)
    assert _platform_event_count(db) == 1

    _run(db, "downgrade")

    assert _platform_event_count(db) == 0
    assert _columns(db, "notification_events")["company_id"]["nullable"] is False
    assert not _table_exists(db, "admin_notification_preferences")
