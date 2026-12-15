"""Migracion 7b2e4f1a8c31 (columna users.has_password, issue #401).

Las pruebas de upgrade/downgrade requieren PostgreSQL real (TEST_DATABASE_URL). El fixture `db` revierte
la transaccion al final, asi que el DDL no persiste. La comprobacion del head de Alembic no necesita BD.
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
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "7b2e4f1a8c31_users_has_password.py"
EXPECTED_REVISION = "7b2e4f1a8c31"
EXPECTED_DOWN_REVISION = "6a1d0c9e3b52"
COLUMN = "has_password"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_7b2e4f1a8c31", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str) -> None:
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _column_info(db):
    """Fila de information_schema.columns para users.has_password, o None si no existe."""
    return db.execute(
        text(
            "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = :column"
        ),
        {"column": COLUMN},
    ).first()


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la columna users.has_password."""
    db.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS has_password"))


def test_la_revision_de_has_password_sigue_en_la_cadena_de_alembic():
    """#401 / #467: 7b2e4f1a8c31 sigue en la cadena de revisiones y hay un unico head (sin BD).

    No se fija el head: las migraciones posteriores (#467) avanzan el head; aqui solo se exige que la revision
    siga alcanzable desde el head.
    """
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert len(script.get_heads()) == 1
    assert EXPECTED_REVISION in {rev.revision for rev in script.walk_revisions()}


def test_la_migracion_apunta_a_la_revision_anterior():
    """#401: 7b2e4f1a8c31 depende de 6a1d0c9e3b52 (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION


@pytest.mark.postgres
def test_upgrade_crea_has_password_not_null_con_default_true_para_existentes(db, _pre_migration_schema):
    """#401: upgrade anade users.has_password NOT NULL con default true para todos los usuarios existentes."""
    google_user_id = uuid.uuid4()
    regular_user_id = uuid.uuid4()
    placeholder_hash = secrets.token_urlsafe(24)
    db.execute(
        text(
            "INSERT INTO users (id, email, hashed_password, google_sub) "
            "VALUES (:id, :email, :h, :sub)"
        ),
        {
            "id": google_user_id,
            "email": f"google_{google_user_id.hex[:6]}@vesotel.com",
            "h": placeholder_hash,
            "sub": f"sub-{secrets.token_hex(8)}",
        },
    )
    db.execute(
        text(
            "INSERT INTO users (id, email, hashed_password, google_sub) "
            "VALUES (:id, :email, :h, NULL)"
        ),
        {
            "id": regular_user_id,
            "email": f"regular_{regular_user_id.hex[:6]}@vesotel.com",
            "h": placeholder_hash,
        },
    )
    db.flush()

    _run(db, "upgrade")

    info = _column_info(db)
    assert info is not None
    assert info.data_type == "boolean"
    assert info.is_nullable == "NO"
    assert "true" in str(info.column_default).lower()

    google_flag = db.execute(
        text("SELECT has_password FROM users WHERE id = :id"), {"id": google_user_id}
    ).scalar_one()
    regular_flag = db.execute(
        text("SELECT has_password FROM users WHERE id = :id"), {"id": regular_user_id}
    ).scalar_one()
    assert google_flag is True
    assert regular_flag is True


@pytest.mark.postgres
def test_downgrade_elimina_has_password_y_permite_round_trip(db, _pre_migration_schema):
    """#401: downgrade elimina users.has_password y upgrade vuelve a crearla sin errores."""
    _run(db, "upgrade")
    assert _column_info(db) is not None

    _run(db, "downgrade")
    assert _column_info(db) is None

    _run(db, "upgrade")
    assert _column_info(db) is not None


@pytest.mark.postgres
def test_downgrade_aborta_si_vista_manual_depende_de_has_password(db, _pre_migration_schema):
    """#401: downgrade aborta si una vista manual lee users.has_password."""
    _run(db, "upgrade")
    db.execute(text('CREATE VIEW "Usuarios Con Clave" AS SELECT id, has_password FROM users'))

    with pytest.raises(RuntimeError, match="Usuarios Con Clave"):
        _run(db, "downgrade")
