"""Migracion b7e1a0d1001e (tabla calendar_feed_tokens, issue #128, feed iCal por membresia).

Las pruebas de upgrade/downgrade, PK, unicidad y FK requieren PostgreSQL real (TEST_DATABASE_URL).
El fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de
Alembic y de la cadena de revisiones no necesita BD.
"""

import hashlib
import importlib.util
import secrets
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.factories import make_company, make_member, make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d1001e_calendar_feed_tokens.py"
EXPECTED_REVISION = "b7e1a0d1001e"
EXPECTED_DOWN_REVISION = "b7e1a0d1001d"
EXPECTED_COLUMNS = {"user_id", "company_id", "token_hash", "created_at"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001e", MIGRATION_PATH)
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
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'calendar_feed_tokens'")).first()
    )


def _columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'calendar_feed_tokens'")
    ).all()
    return {row[0] for row in rows}


def _constraint_names(db) -> set[str]:
    rows = db.execute(
        text(
            "SELECT constraint_name FROM information_schema.table_constraints WHERE table_name = 'calendar_feed_tokens'"
        )
    ).all()
    return {row[0] for row in rows}


def _hash_de_prueba() -> str:
    """Hash con forma de token_hash; el token en claro se genera y se descarta, no se guarda."""
    return hashlib.sha256(secrets.token_urlsafe(32).encode()).hexdigest()


def _insert_token(db, user_id, company_id, token_hash: str) -> None:
    db.execute(
        text(
            "INSERT INTO calendar_feed_tokens (user_id, company_id, token_hash, created_at) "
            "VALUES (:user_id, :company_id, :token_hash, now())"
        ),
        {"user_id": str(user_id), "company_id": str(company_id), "token_hash": token_hash},
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la tabla calendar_feed_tokens."""
    db.execute(text("DROP TABLE IF EXISTS calendar_feed_tokens"))


@pytest.mark.postgres
def test_upgrade_crea_calendar_feed_tokens_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """R-ACC-97, #128: upgrade crea calendar_feed_tokens solo con user_id, company_id, token_hash y created_at."""
    assert not _table_exists(db)

    _run(db, "upgrade")

    assert _table_exists(db)
    assert _columns(db) == EXPECTED_COLUMNS


@pytest.mark.postgres
def test_upgrade_nombra_las_restricciones_del_contrato(db, _pre_migration_schema):
    """R-ACC-97, #128: PK, unicidad de token_hash y FK compuesta llevan los nombres del contrato."""
    _run(db, "upgrade")

    nombres = _constraint_names(db)
    assert {
        "pk_calendar_feed_tokens",
        "uq_calendar_feed_tokens_token_hash",
        "fk_calendar_feed_tokens_member",
    } <= nombres


@pytest.mark.postgres
def test_pk_compuesta_user_id_company_id_es_unica(db, _pre_migration_schema):
    """R-ACC-97, #128: un usuario tiene como mucho un token por empresa (PK (user_id, company_id))."""
    _run(db, "upgrade")
    user = make_user(db)
    company = make_company(db)
    make_member(db, user, company)
    _insert_token(db, user.id, company.id, _hash_de_prueba())

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_token(db, user.id, company.id, _hash_de_prueba())


@pytest.mark.postgres
def test_token_hash_es_unico(db, _pre_migration_schema):
    """R-ACC-97, #128: dos filas no pueden compartir token_hash (el hash identifica el token)."""
    _run(db, "upgrade")
    user_a = make_user(db)
    user_b = make_user(db)
    company = make_company(db)
    make_member(db, user_a, company)
    make_member(db, user_b, company)
    token_hash = _hash_de_prueba()
    _insert_token(db, user_a.id, company.id, token_hash)

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_token(db, user_b.id, company.id, token_hash)


@pytest.mark.postgres
def test_fk_compuesta_exige_membresia_existente(db, _pre_migration_schema):
    """R-ACC-97, #128: no se puede crear token para un par (usuario, empresa) sin fila en company_members."""
    _run(db, "upgrade")
    user = make_user(db)
    company = make_company(db)

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_token(db, user.id, company.id, _hash_de_prueba())


@pytest.mark.postgres
def test_downgrade_elimina_calendar_feed_tokens(db, _pre_migration_schema):
    """R-ACC-97, #128: downgrade elimina la tabla calendar_feed_tokens."""
    _run(db, "upgrade")
    assert _table_exists(db)

    _run(db, "downgrade")

    assert not _table_exists(db)


def test_unico_head_de_alembic_es_la_revision_de_calendar_feed_tokens():
    """R-ACC-97, #128: hay un unico head de Alembic y es 5a8e2c1f9d07 (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """R-ACC-97, #128: b7e1a0d1001e depende de b7e1a0d1001d (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
