"""Migracion b7e1a0d10017 (verificacion de email y tabla email_verification_tokens) sobre PostgreSQL real.

Requiere TEST_DATABASE_URL. Cada test parte del esquema previo a la migracion (elimina
`email_verification_tokens` y `users.email_verified_at` si existen). El fixture `db`
revierte la transaccion al final, asi que ni el DDL ni los datos persisten.
"""

import importlib.util
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

pytestmark = pytest.mark.postgres

MIGRATION_PATH = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "b7e1a0d10017_email_verification.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d10017", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str) -> None:
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _has_column(db, table: str, column: str) -> bool:
    return bool(
        db.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).first()
    )


def _has_table(db, table: str) -> bool:
    return bool(
        db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": f"public.{table}"}).scalar()
    )


def _has_index(db, index_name: str) -> bool:
    return bool(
        db.execute(
            text("SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = :i"),
            {"i": index_name},
        ).first()
    )


@pytest.fixture(autouse=True)
def _pre_migration_schema(db):
    """Esquema previo: sin tabla email_verification_tokens ni columna users.email_verified_at."""
    db.execute(text("DROP TABLE IF EXISTS email_verification_tokens"))
    db.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS email_verified_at"))


def test_migration_file_declares_expected_revisions():
    module = _load_migration()

    assert module.revision == "b7e1a0d10017"
    assert module.down_revision == "b7e1a0d10016"


def test_upgrade_adds_nullable_timestamptz_and_backfills_existing_users(db):
    """R-ACC-83: la migracion anade users.email_verified_at y rellena los usuarios existentes."""
    existing_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO users (id, email, hashed_password) "
            "VALUES (:id, :email, 'hash')"
        ),
        {"id": existing_id, "email": f"legacy_{existing_id.hex[:6]}@vesotel.com"},
    )
    db.flush()

    _run(db, "upgrade")

    col = db.execute(
        text(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'email_verified_at'"
        )
    ).one()
    assert col.data_type == "timestamp with time zone"
    assert col.is_nullable == "YES"

    verified_at = db.execute(
        text("SELECT email_verified_at FROM users WHERE id = :id"),
        {"id": existing_id},
    ).scalar_one()
    assert verified_at is not None


def test_upgrade_creates_email_verification_tokens_table_and_index(db):
    """R-ACC-85: la migracion crea email_verification_tokens con token_hash de 64 chars e indice."""
    _run(db, "upgrade")

    assert _has_table(db, "email_verification_tokens")
    assert _has_index(db, "ix_email_verification_tokens_user_id")

    cols = {
        row.column_name: (row.data_type, row.is_nullable, row.character_maximum_length)
        for row in db.execute(
            text(
                "SELECT column_name, data_type, is_nullable, character_maximum_length "
                "FROM information_schema.columns WHERE table_name = 'email_verification_tokens'"
            )
        ).all()
    }
    assert cols["id"][0] == "uuid"
    assert cols["id"][1] == "NO"
    assert cols["user_id"][0] == "uuid"
    assert cols["user_id"][1] == "NO"
    assert cols["token_hash"] == ("character varying", "NO", 64)
    assert cols["expires_at"] == ("timestamp with time zone", "NO", None)
    assert cols["used_at"] == ("timestamp with time zone", "YES", None)
    assert cols["created_at"] == ("timestamp with time zone", "NO", None)


def test_downgrade_drops_tokens_table_index_and_column_and_round_trips(db):
    _run(db, "upgrade")
    assert _has_table(db, "email_verification_tokens")
    assert _has_column(db, "users", "email_verified_at")

    _run(db, "downgrade")

    assert not _has_table(db, "email_verification_tokens")
    assert not _has_index(db, "ix_email_verification_tokens_user_id")
    assert not _has_column(db, "users", "email_verified_at")

    _run(db, "upgrade")
    assert _has_table(db, "email_verification_tokens")
    assert _has_column(db, "users", "email_verified_at")


def test_downgrade_aborts_if_manual_view_depends_on_email_verified_at(db):
    _run(db, "upgrade")
    db.execute(text('CREATE VIEW "Usuarios Verificados" AS SELECT id, email_verified_at FROM users'))

    with pytest.raises(RuntimeError, match="Usuarios Verificados"):
        _run(db, "downgrade")
