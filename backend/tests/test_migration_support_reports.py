"""Migracion b7e1a0d10018 (tabla support_reports, issue #59).

Las pruebas de upgrade/downgrade requieren PostgreSQL real (TEST_DATABASE_URL). El fixture `db` revierte
la transaccion al final, asi que el DDL no persiste. La comprobacion del head de Alembic no necesita BD.
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d10018_support_reports.py"
EXPECTED_REVISION = "b7e1a0d10018"
EXPECTED_DOWN_REVISION = "b7e1a0d10017"
EXPECTED_COLUMNS = {
    "id",
    "user_id",
    "company_id",
    "type",
    "subject",
    "description",
    "url",
    "technical_detail",
    "user_agent",
    "status",
    "created_at",
}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d10018", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _table_exists(db) -> bool:
    return bool(
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'support_reports'")).first()
    )


def _columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'support_reports'")
    ).all()
    return {row[0] for row in rows}


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la tabla support_reports."""
    db.execute(text("DROP TABLE IF EXISTS support_reports"))


@pytest.mark.postgres
def test_upgrade_crea_support_reports_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """Issue #59: upgrade crea support_reports con las once columnas del contrato."""
    assert not _table_exists(db)

    _run(db, "upgrade")

    assert _table_exists(db)
    assert _columns(db) == EXPECTED_COLUMNS


@pytest.mark.postgres
def test_downgrade_elimina_support_reports(db, _pre_migration_schema):
    """Issue #59: downgrade elimina la tabla support_reports."""
    _run(db, "upgrade")
    assert _table_exists(db)

    _run(db, "downgrade")

    assert not _table_exists(db)


def test_unico_head_de_alembic_es_la_revision_de_support_reports():
    """Issue #59: hay un unico head de Alembic y es el de la ultima migracion (b7e1a0d1001a, issue #279; sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """Issue #59: b7e1a0d10018 depende de b7e1a0d10017 (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
