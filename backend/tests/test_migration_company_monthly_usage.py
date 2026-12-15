"""Migracion b7e1a0d1001c (tabla company_monthly_usage, issue #280, pico mensual por empresa).

Las pruebas de upgrade/downgrade, PK compuesta, defaults y borrado en cascada requieren PostgreSQL real
(TEST_DATABASE_URL). El fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La
comprobacion del head de Alembic y de la cadena de revisiones no necesita BD.
"""

import importlib.util
from datetime import date
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.factories import make_company

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d1001c_company_monthly_usage.py"
EXPECTED_REVISION = "b7e1a0d1001c"
EXPECTED_DOWN_REVISION = "b7e1a0d1001b"
EXPECTED_COLUMNS = {"company_id", "month", "peak_monitors", "peak_managers", "updated_at"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001c", MIGRATION_PATH)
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
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'company_monthly_usage'")).first()
    )


def _columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'company_monthly_usage'")
    ).all()
    return {row[0] for row in rows}


def _insert_usage(db, company_id, month: date, peak_monitors: int = 0, peak_managers: int = 0) -> None:
    db.execute(
        text(
            "INSERT INTO company_monthly_usage (company_id, month, peak_monitors, peak_managers, updated_at) "
            "VALUES (:company_id, :month, :peak_monitors, :peak_managers, now())"
        ),
        {
            "company_id": str(company_id),
            "month": month,
            "peak_monitors": peak_monitors,
            "peak_managers": peak_managers,
        },
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la tabla company_monthly_usage."""
    db.execute(text("DROP TABLE IF EXISTS company_monthly_usage"))


@pytest.mark.postgres
def test_upgrade_crea_company_monthly_usage_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """#280 (R-MOD-23): upgrade crea company_monthly_usage con company_id, month, picos y updated_at."""
    assert not _table_exists(db)

    _run(db, "upgrade")

    assert _table_exists(db)
    assert _columns(db) == EXPECTED_COLUMNS


@pytest.mark.postgres
def test_pk_compuesta_rechaza_el_mismo_mes_dos_veces_para_una_empresa(db, _pre_migration_schema):
    """#280 (R-MOD-23): (company_id, month) es la clave primaria; una fila por empresa y mes."""
    _run(db, "upgrade")
    company = make_company(db)
    _insert_usage(db, company.id, date(2026, 5, 1))

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_usage(db, company.id, date(2026, 5, 1))


@pytest.mark.postgres
def test_picos_por_defecto_son_cero(db, _pre_migration_schema):
    """#280 (R-MOD-23): peak_monitors y peak_managers valen 0 si no se indican al insertar."""
    _run(db, "upgrade")
    company = make_company(db)

    db.execute(
        text("INSERT INTO company_monthly_usage (company_id, month, updated_at) VALUES (:c, :m, now())"),
        {"c": str(company.id), "m": date(2026, 5, 1)},
    )

    row = db.execute(
        text("SELECT peak_monitors, peak_managers FROM company_monthly_usage WHERE company_id = :c"),
        {"c": str(company.id)},
    ).one()
    assert tuple(row) == (0, 0)


@pytest.mark.postgres
def test_borrar_empresa_elimina_sus_picos_en_cascada(db, _pre_migration_schema):
    """#280 (R-MOD-23, aislamiento): company_monthly_usage.company_id es FK con ON DELETE CASCADE."""
    _run(db, "upgrade")
    company = make_company(db)
    _insert_usage(db, company.id, date(2026, 5, 1), peak_monitors=3)

    db.execute(text("DELETE FROM companies WHERE id = :id"), {"id": str(company.id)})

    remaining = db.execute(
        text("SELECT count(*) FROM company_monthly_usage WHERE company_id = :id"), {"id": str(company.id)}
    ).scalar()
    assert remaining == 0


@pytest.mark.postgres
def test_downgrade_elimina_company_monthly_usage(db, _pre_migration_schema):
    """#280: downgrade elimina la tabla company_monthly_usage."""
    _run(db, "upgrade")
    assert _table_exists(db)

    _run(db, "downgrade")

    assert not _table_exists(db)


def test_unico_head_de_alembic_es_el_actual():
    """#280, #128: hay un unico head de Alembic, 5a8e2c1f9d07 tras push_notifications_module (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """#280: b7e1a0d1001c depende de b7e1a0d1001b (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
