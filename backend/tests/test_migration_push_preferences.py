"""Migracion de push_preferences y avisos programados (issue #99, preferencias push y horas de silencio).

La migracion se localiza con el glob `*_push_preferences.py` en backend/migrations/versions (la revision se
decide al crearla). Las pruebas de upgrade/downgrade requieren PostgreSQL real (TEST_DATABASE_URL). El fixture
`db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de Alembic y de la
cadena de revisiones no necesita BD.
"""

import importlib.util
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.factories import make_company, make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
EXPECTED_DOWN_REVISION = "5a8e2c1f9d07"
EXPECTED_PREFERENCES_COLUMNS = {
    "id",
    "company_id",
    "user_id",
    "push_enabled",
    "push_work_logs",
    "push_broadcasts",
    "quiet_hours",
    "consent_at",
    "consent_revoked_at",
    "updated_at",
}
NEW_EVENT_COLUMNS = ("deliver_after", "expires_at")


def _migration_path() -> Path:
    matches = sorted((MIGRATIONS_DIR / "versions").glob("*_push_preferences.py"))
    assert len(matches) == 1, f"falta la migracion *_push_preferences.py en {MIGRATIONS_DIR / 'versions'}"
    return matches[0]


def _load_migration():
    path = _migration_path()
    spec = importlib.util.spec_from_file_location(f"migration_{path.stem}", path)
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


def _insert_preferences(db, company_id, user_id) -> None:
    db.execute(
        text(
            "INSERT INTO push_preferences (id, company_id, user_id, push_enabled, push_work_logs, "
            "push_broadcasts, updated_at) "
            "VALUES (:id, :company_id, :user_id, false, true, true, :now)"
        ),
        {
            "id": str(uuid.uuid4()),
            "company_id": str(company_id),
            "user_id": str(user_id),
            "now": datetime.now(UTC),
        },
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin push_preferences y sin las dos columnas nuevas de notification_events."""
    db.execute(text("DROP TABLE IF EXISTS push_preferences"))
    db.execute(text("DROP INDEX IF EXISTS ix_work_logs_start_date"))
    for column in NEW_EVENT_COLUMNS:
        db.execute(text(f"ALTER TABLE notification_events DROP COLUMN IF EXISTS {column}"))


def test_la_migracion_apunta_a_la_revision_5a8e2c1f9d07():
    """#99 migracion: la nueva revision depende de 5a8e2c1f9d07 (sin BD)."""
    module = _load_migration()

    assert module.down_revision == EXPECTED_DOWN_REVISION


def test_unico_head_de_alembic_es_la_nueva_migracion():
    """#99 migracion: hay un unico head de Alembic y es el vigente (#401 users_has_password) (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


@pytest.mark.postgres
def test_upgrade_crea_push_preferences_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """#99 migracion: upgrade crea push_preferences con las columnas del contrato."""
    assert not _table_exists(db, "push_preferences")

    _run(db, "upgrade")

    assert _table_exists(db, "push_preferences")
    assert _columns(db, "push_preferences") == EXPECTED_PREFERENCES_COLUMNS


@pytest.mark.postgres
def test_upgrade_anade_deliver_after_y_expires_at_a_notification_events(db, _pre_migration_schema):
    """#99 migracion: upgrade anade deliver_after y expires_at (nulas) a notification_events."""
    columns_before = _columns(db, "notification_events")
    assert not set(NEW_EVENT_COLUMNS) & columns_before

    _run(db, "upgrade")

    columns_after = _columns(db, "notification_events")
    assert set(NEW_EVENT_COLUMNS) <= columns_after


@pytest.mark.postgres
def test_upgrade_y_downgrade_gestionan_los_indices_de_busqueda(db, _pre_migration_schema):
    """#99 migracion: upgrade crea ix_work_logs_start_date y el indice de recordatorios; downgrade los elimina."""
    names = ("ix_work_logs_start_date", "ix_notification_events_reminder_lookup")
    query = text("SELECT indexname FROM pg_indexes WHERE indexname = ANY(:names)")
    db.execute(text("DROP INDEX IF EXISTS ix_work_logs_start_date"))

    _run(db, "upgrade")
    assert {row[0] for row in db.execute(query, {"names": list(names)})} == set(names)

    _run(db, "downgrade")
    assert not list(db.execute(query, {"names": list(names)}))


@pytest.mark.postgres
def test_par_empresa_usuario_es_unico(db, _pre_migration_schema):
    """#99 migracion: no pueden coexistir dos filas de preferencias para la misma empresa y usuario."""
    _run(db, "upgrade")
    company = make_company(db)
    user = make_user(db)
    _insert_preferences(db, company.id, user.id)

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_preferences(db, company.id, user.id)


@pytest.mark.postgres
def test_downgrade_elimina_push_preferences_y_las_columnas_nuevas(db, _pre_migration_schema):
    """#99 migracion: downgrade elimina push_preferences y deliver_after/expires_at de notification_events."""
    _run(db, "upgrade")
    assert _table_exists(db, "push_preferences")

    _run(db, "downgrade")

    assert not _table_exists(db, "push_preferences")
    assert not set(NEW_EVENT_COLUMNS) & _columns(db, "notification_events")
