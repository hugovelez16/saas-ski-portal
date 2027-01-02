"""Migracion b7e1a0d10020 (columnas de rotacion en user_sessions, issue #777).

Las pruebas de upgrade/downgrade requieren PostgreSQL real (TEST_DATABASE_URL). El fixture `db` revierte
la transaccion al final, asi que el DDL no persiste. Las comprobaciones de cadena no necesitan BD.
"""

import importlib.util
import secrets
import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d10020_user_sessions_rotation.py"
EXPECTED_REVISION = "b7e1a0d10020"
EXPECTED_DOWN_REVISION = "b7e1a0d1001f"
COLUMNS = ("previous_refresh_token_hash", "rotated_at")


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d10020", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str) -> None:
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _column_info(db, column: str):
    """Fila de information_schema.columns para user_sessions.<column>, o None si no existe."""
    return db.execute(
        text(
            "SELECT data_type, character_maximum_length, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'user_sessions' AND column_name = :column"
        ),
        {"column": column},
    ).first()


def _count_session(db, session_id) -> int:
    return db.execute(
        text("SELECT count(*) FROM user_sessions WHERE id = :id"), {"id": session_id}
    ).scalar_one()


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin las columnas de rotacion en user_sessions."""
    for column in COLUMNS:
        db.execute(text(f"ALTER TABLE user_sessions DROP COLUMN IF EXISTS {column}"))


def _insert_user_and_session(db) -> uuid.UUID:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    db.execute(
        text("INSERT INTO users (id, email, hashed_password) VALUES (:id, :email, :h)"),
        {
            "id": user_id,
            "email": f"rot_{user_id.hex[:6]}@vesotel.com",
            "h": secrets.token_urlsafe(24),
        },
    )
    db.execute(
        text(
            "INSERT INTO user_sessions (id, user_id, refresh_token_hash) VALUES (:id, :user_id, :hash)"
        ),
        {"id": session_id, "user_id": user_id, "hash": secrets.token_hex(32)},
    )
    db.flush()
    return session_id


def test_la_revision_de_rotacion_sigue_en_la_cadena_de_alembic():
    """#777: b7e1a0d10020 sigue en la cadena de revisiones y hay un unico head (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert len(script.get_heads()) == 1
    assert EXPECTED_REVISION in {rev.revision for rev in script.walk_revisions()}


def test_la_migracion_apunta_a_la_revision_anterior():
    """#777: b7e1a0d10020 depende de b7e1a0d1001f (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION


@pytest.mark.postgres
def test_upgrade_anade_columnas_anulables_y_conserva_fila_existente(db, _pre_migration_schema):
    """#777: upgrade anade previous_refresh_token_hash (varchar 64) y rotated_at (timestamptz), anulables.

    Una sesion existente conserva su fila y ambas columnas quedan NULL.
    """
    session_id = _insert_user_and_session(db)

    _run(db, "upgrade")

    hash_info = _column_info(db, "previous_refresh_token_hash")
    assert hash_info is not None
    assert hash_info.data_type == "character varying"
    assert hash_info.character_maximum_length == 64
    assert hash_info.is_nullable == "YES"

    rotated_info = _column_info(db, "rotated_at")
    assert rotated_info is not None
    assert rotated_info.data_type == "timestamp with time zone"
    assert rotated_info.is_nullable == "YES"

    assert _count_session(db, session_id) == 1
    values = db.execute(
        text("SELECT previous_refresh_token_hash, rotated_at FROM user_sessions WHERE id = :id"),
        {"id": session_id},
    ).one()
    assert values.previous_refresh_token_hash is None
    assert values.rotated_at is None


@pytest.mark.postgres
def test_downgrade_elimina_columnas_conservando_la_fila_y_permite_round_trip(db, _pre_migration_schema):
    """#777: downgrade elimina las columnas y conserva la fila; upgrade vuelve a crearlas sin errores."""
    session_id = _insert_user_and_session(db)
    _run(db, "upgrade")
    assert _column_info(db, "previous_refresh_token_hash") is not None
    assert _column_info(db, "rotated_at") is not None

    _run(db, "downgrade")
    assert _column_info(db, "previous_refresh_token_hash") is None
    assert _column_info(db, "rotated_at") is None
    assert _count_session(db, session_id) == 1

    _run(db, "upgrade")
    assert _column_info(db, "previous_refresh_token_hash") is not None
    assert _column_info(db, "rotated_at") is not None
    assert _count_session(db, session_id) == 1


@pytest.mark.postgres
def test_downgrade_aborta_si_vista_manual_depende_de_las_columnas(db, _pre_migration_schema):
    """#777: downgrade aborta con RuntimeError si una vista manual lee una columna de rotacion."""
    _run(db, "upgrade")
    db.execute(text('CREATE VIEW "Sesiones Rotadas" AS SELECT id, rotated_at FROM user_sessions'))

    with pytest.raises(RuntimeError, match="Sesiones Rotadas"):
        _run(db, "downgrade")
