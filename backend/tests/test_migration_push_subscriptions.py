"""Migracion b7e1a0d10019 (tabla push_subscriptions, issue #96, Web Push F1).

Las pruebas de upgrade/downgrade y unicidad de endpoint requieren PostgreSQL real (TEST_DATABASE_URL).
El fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de
Alembic y de la cadena de revisiones no necesita BD.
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
from sqlalchemy.exc import IntegrityError

from tests.factories import make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d10019_push_subscriptions.py"
EXPECTED_REVISION = "b7e1a0d10019"
EXPECTED_DOWN_REVISION = "b7e1a0d10018"
EXPECTED_COLUMNS = {
    "id",
    "user_id",
    "endpoint",
    "p256dh",
    "auth",
    "user_agent",
    "created_at",
    "last_success_at",
    "disabled_at",
}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d10019", MIGRATION_PATH)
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
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'push_subscriptions'")).first()
    )


def _columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'push_subscriptions'")
    ).all()
    return {row[0] for row in rows}


def _insert_subscription(db, user_id, endpoint: str) -> None:
    db.execute(
        text(
            "INSERT INTO push_subscriptions (id, user_id, endpoint, p256dh, auth, created_at) "
            "VALUES (:id, :user_id, :endpoint, :p256dh, :auth, now())"
        ),
        {
            "id": str(uuid.uuid4()),
            "user_id": str(user_id),
            "endpoint": endpoint,
            "p256dh": secrets.token_urlsafe(65),
            "auth": secrets.token_urlsafe(16),
        },
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la tabla push_subscriptions."""
    db.execute(text("DROP TABLE IF EXISTS push_subscriptions"))


@pytest.mark.postgres
def test_upgrade_crea_push_subscriptions_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """Issue #96: upgrade crea push_subscriptions con las nueve columnas del contrato."""
    assert not _table_exists(db)

    _run(db, "upgrade")

    assert _table_exists(db)
    assert _columns(db) == EXPECTED_COLUMNS


@pytest.mark.postgres
def test_endpoint_es_unico(db, _pre_migration_schema):
    """Issue #96: dos suscripciones con el mismo endpoint no pueden coexistir."""
    _run(db, "upgrade")
    user = make_user(db)
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"
    _insert_subscription(db, user.id, endpoint)

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_subscription(db, user.id, endpoint)


@pytest.mark.postgres
def test_downgrade_elimina_push_subscriptions(db, _pre_migration_schema):
    """Issue #96: downgrade elimina la tabla push_subscriptions."""
    _run(db, "upgrade")
    assert _table_exists(db)

    _run(db, "downgrade")

    assert not _table_exists(db)


def test_unico_head_de_alembic_es_la_revision_de_push_subscriptions():
    """Issue #96: hay un unico head de Alembic y es b7e1a0d10019 (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """Issue #96: b7e1a0d10019 depende de b7e1a0d10018 (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
