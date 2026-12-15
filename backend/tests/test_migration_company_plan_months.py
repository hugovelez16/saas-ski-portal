"""Migracion b7e1a0d1001a (tabla company_plan_months, issue #279, meses activos por empresa).

Las pruebas de upgrade/downgrade, PK compuesta y borrado en cascada requieren PostgreSQL real (TEST_DATABASE_URL).
El fixture `db` revierte la transaccion al final, asi que el DDL no persiste. La comprobacion del head de
Alembic y de la cadena de revisiones no necesita BD.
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
MIGRATION_PATH = MIGRATIONS_DIR / "versions" / "b7e1a0d1001a_company_plan_months.py"
EXPECTED_REVISION = "b7e1a0d1001a"
EXPECTED_DOWN_REVISION = "b7e1a0d10019"
EXPECTED_COLUMNS = {"company_id", "month", "is_active", "updated_at"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001a", MIGRATION_PATH)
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
        db.execute(text("SELECT 1 FROM information_schema.tables WHERE table_name = 'company_plan_months'")).first()
    )


def _columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_name = 'company_plan_months'")
    ).all()
    return {row[0] for row in rows}


def _insert_plan_month(db, company_id, month: date, is_active: bool = True) -> None:
    db.execute(
        text(
            "INSERT INTO company_plan_months (company_id, month, is_active, updated_at) "
            "VALUES (:company_id, :month, :is_active, now())"
        ),
        {"company_id": str(company_id), "month": month, "is_active": is_active},
    )


@pytest.fixture
def _pre_migration_schema(db):
    """Esquema previo: sin la tabla company_plan_months."""
    db.execute(text("DROP TABLE IF EXISTS company_plan_months"))


@pytest.mark.postgres
def test_upgrade_crea_company_plan_months_con_las_columnas_del_contrato(db, _pre_migration_schema):
    """Issue #279: upgrade crea company_plan_months con las cuatro columnas del contrato."""
    assert not _table_exists(db)

    _run(db, "upgrade")

    assert _table_exists(db)
    assert _columns(db) == EXPECTED_COLUMNS


@pytest.mark.postgres
def test_pk_compuesta_rechaza_el_mismo_mes_dos_veces_para_una_empresa(db, _pre_migration_schema):
    """Issue #279: (company_id, month) es la clave primaria; dos filas del mismo mes para una empresa no coexisten."""
    _run(db, "upgrade")
    company = make_company(db)
    _insert_plan_month(db, company.id, date(2026, 5, 1))

    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _insert_plan_month(db, company.id, date(2026, 5, 1), is_active=False)


@pytest.mark.postgres
def test_borrar_empresa_elimina_sus_meses_en_cascada(db, _pre_migration_schema):
    """Issue #279: company_plan_months.company_id es FK con ON DELETE CASCADE."""
    _run(db, "upgrade")
    company = make_company(db)
    _insert_plan_month(db, company.id, date(2026, 5, 1))

    db.execute(text("DELETE FROM companies WHERE id = :id"), {"id": str(company.id)})

    remaining = db.execute(
        text("SELECT count(*) FROM company_plan_months WHERE company_id = :id"), {"id": str(company.id)}
    ).scalar()
    assert remaining == 0


@pytest.mark.postgres
def test_downgrade_elimina_company_plan_months(db, _pre_migration_schema):
    """Issue #279: downgrade elimina la tabla company_plan_months."""
    _run(db, "upgrade")
    assert _table_exists(db)

    _run(db, "downgrade")

    assert not _table_exists(db)


def test_unico_head_de_alembic_es_la_revision_de_company_plan_months():
    """Issue #279: hay un unico head de Alembic y es b7e1a0d1001a (sin BD)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0a0005026760"]  # #467: head actual tras admin_notification_preferences


def test_la_migracion_apunta_a_la_revision_anterior():
    """Issue #279: b7e1a0d1001a depende de b7e1a0d10019 (sin BD)."""
    module = _load_migration()

    assert module.revision == EXPECTED_REVISION
    assert module.down_revision == EXPECTED_DOWN_REVISION
