"""Migracion b7e1a0d1001d (columna users.google_sub, issue #272, R-ACC-95).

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
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d1001d_users_google_sub.py"
EXPECTED_REVISION = "b7e1a0d1001d"
EXPECTED_DOWN_REVISION = "b7e1a0d1001c"
COLUMN = "google_sub"
UNIQUE_CONSTRAINT = "uq_users_google_sub"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001d", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _column_info(db):
    """Fila de information_schema.columns para users.google_sub, o None si no existe."""
    return db.execute(
        text(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = :column"
        ),
        {"column": COLUMN},
    ).first()


def _unique_constraint_exists(db) -> bool:
    return bool(
        db.execute(
            text("SELECT 1 FROM pg_constraint WHERE conname = :name AND contype = 'u'"),
            {"name": UNIQUE_CONSTRAINT},
        ).first()
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la columna google_sub (DROP COLUMN arrastra la restriccion unica)."""
    db.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS google_sub"))


@pytest.mark.postgres
def test_upgrade_crea_google_sub_nullable_con_restriccion_unica(db, _pre_migration_schema):
    """R-ACC-95 (#272): upgrade crea users.google_sub nullable y la restriccion uq_users_google_sub."""
    assert _column_info(db) is None
    assert not _unique_constraint_exists(db)

    _run(db, "upgrade")

    info = _column_info(db)
    assert info is not None
    assert info[0] == "YES"
    assert _unique_constraint_exists(db)


@pytest.mark.postgres
def test_downgrade_elimina_google_sub_y_su_restriccion_unica(db, _pre_migration_schema):
    """R-ACC-95 (#272): downgrade elimina la columna users.google_sub y la restriccion uq_users_google_sub."""
    _run(db, "upgrade")
    assert _column_info(db) is not None
    assert _unique_constraint_exists(db)

    _run(db, "downgrade")

    assert _column_info(db) is None
    assert not _unique_constraint_exists(db)


def test_unico_head_de_alembic_es_la_revision_de_google_sub():
    """R-ACC-95 (#272): hay un unico head de Alembic y es b7e1a0d1001d (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """R-ACC-95 (#272): b7e1a0d1001d depende de b7e1a0d1001c (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
