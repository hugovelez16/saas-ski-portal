"""Migracion b7e1a0d1001b (tablas notification_events y company_notification_settings, issue #97, F2 push).

Las pruebas de upgrade/downgrade y de borrado en cascada requieren PostgreSQL real (TEST_DATABASE_URL).
El fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de
Alembic y de la cadena de revisiones no necesita BD.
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

from tests.factories import make_company

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d1001b_notification_events.py"
EXPECTED_REVISION = "b7e1a0d1001b"
EXPECTED_DOWN_REVISION = "b7e1a0d1001a"
EXPECTED_EVENT_COLUMNS = {
    "id",
    "company_id",
    "kind",
    "target_user_id",
    "title",
    "body",
    "url",
    "created_by",
    "created_at",
    "sent_at",
    "status",
    "attempts",
}
EXPECTED_SETTINGS_COLUMNS = {"company_id", "mode", "email_fallback", "templates", "updated_by", "updated_at"}
TABLES = ("notification_events", "company_notification_settings")


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001b", MIGRATION_PATH)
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


def _columns(db, table: str) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"), {"t": table}
    ).all()
    return {row[0] for row in rows}


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin las dos tablas de avisos."""
    for table in TABLES:
        db.execute(text(f"DROP TABLE IF EXISTS {table}"))


@pytest.mark.postgres
def test_upgrade_crea_notification_events_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """#97: upgrade crea notification_events con las columnas del contrato."""
    assert not _table_exists(db, "notification_events")

    _run(db, "upgrade")

    assert _table_exists(db, "notification_events")
    assert _columns(db, "notification_events") == EXPECTED_EVENT_COLUMNS


@pytest.mark.postgres
def test_upgrade_crea_company_notification_settings_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """#97: upgrade crea company_notification_settings con las columnas del contrato."""
    assert not _table_exists(db, "company_notification_settings")

    _run(db, "upgrade")

    assert _table_exists(db, "company_notification_settings")
    assert _columns(db, "company_notification_settings") == EXPECTED_SETTINGS_COLUMNS


@pytest.mark.postgres
def test_borrar_empresa_elimina_sus_eventos_en_cascada(db, _pre_migration_schema):
    """#97: notification_events.company_id es FK con ON DELETE CASCADE."""
    _run(db, "upgrade")
    company = make_company(db)
    db.execute(
        text(
            "INSERT INTO notification_events (id, company_id, kind, target_user_id, title, body, url, created_at, status, attempts) "
            "SELECT :id, :company_id, 'work_log_assigned', u.id, 'Aviso', 'Cuerpo', '/worker/work-logs', now(), 'pendiente', 0 "
            "FROM users u LIMIT 1"
        ),
        {"id": str(uuid.uuid4()), "company_id": str(company.id)},
    )

    db.execute(text("DELETE FROM companies WHERE id = :id"), {"id": str(company.id)})

    remaining = db.execute(
        text("SELECT count(*) FROM notification_events WHERE company_id = :id"), {"id": str(company.id)}
    ).scalar()
    assert remaining == 0


@pytest.mark.postgres
def test_downgrade_elimina_las_dos_tablas(db, _pre_migration_schema):
    """#97: downgrade elimina notification_events y company_notification_settings."""
    _run(db, "upgrade")
    assert _table_exists(db, "notification_events")
    assert _table_exists(db, "company_notification_settings")

    _run(db, "downgrade")

    assert not _table_exists(db, "notification_events")
    assert not _table_exists(db, "company_notification_settings")


def test_unico_head_de_alembic_es_la_revision_de_notification_events():
    """#97: hay un unico head de Alembic (sin BD). Desde #280 el head es b7e1a0d1001c, que depende de esta."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """#97: b7e1a0d1001b depende de b7e1a0d1001a (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
