"""Migracion b7e1a0d10016 (is_gross por miembro, R-TAR-05, R-TAR-07) sobre PostgreSQL real.

Requiere TEST_DATABASE_URL. La base de pruebas puede estar en una revision anterior o en head: cada
test parte del esquema previo a la migracion (se elimina `company_members.is_gross` si existe) y los
miembros se insertan con SQL directo, sin pasar por el modelo ORM, que ya declara la columna.
El fixture `db` revierte la transaccion al final, asi que ni el DDL ni los datos persisten.
"""

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import models
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from tests.factories import make_company, make_user, make_work_log

pytestmark = pytest.mark.postgres

MIGRATION_PATH = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "b7e1a0d10016_member_is_gross.py"

MIXED = {
    "particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {}},
    "tutorial": {"base_rate": 100.0, "is_gross": False},
}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d10016", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _has_column(db) -> bool:
    return bool(
        db.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'company_members' AND column_name = 'is_gross'"
            )
        ).first()
    )


@pytest.fixture(autouse=True)
def _pre_migration_schema(db):
    """Esquema previo: company_members sin la columna is_gross."""
    db.execute(text("ALTER TABLE company_members DROP COLUMN IF EXISTS is_gross"))


def _legacy_member(db, rates, *, company=None):
    """Inserta una membresia sin tocar la columna is_gross (todavia inexistente)."""
    company = company or make_company(db)
    user = make_user(db)
    db.flush()
    db.execute(
        text(
            "INSERT INTO company_members (user_id, company_id, role, is_active, rates_config) "
            "VALUES (:user_id, :company_id, 'worker', true, CAST(:rates AS jsonb))"
        ),
        {"user_id": user.id, "company_id": company.id, "rates": json.dumps(rates)},
    )
    return company, user


def _rates_of(db, user, company):
    return db.execute(
        text("SELECT rates_config FROM company_members WHERE user_id = :u AND company_id = :c"),
        {"u": user.id, "c": company.id},
    ).scalar_one()


def _is_gross_of(db, user, company):
    return db.execute(
        text("SELECT is_gross FROM company_members WHERE user_id = :u AND company_id = :c"),
        {"u": user.id, "c": company.id},
    ).scalar_one()


def _set_is_gross(db, user, company, value):
    db.execute(
        text("UPDATE company_members SET is_gross = :v WHERE user_id = :u AND company_id = :c"),
        {"v": value, "u": user.id, "c": company.id},
    )


def test_migration_file_declares_expected_revisions():
    module = _load_migration()

    assert module.revision == "b7e1a0d10016"
    assert module.down_revision == "b7e1a0d10015"


# --- upgrade ---


def test_upgrade_adds_non_nullable_boolean_column_defaulting_to_false(db):
    _legacy_member(db, {})

    _run(db, "upgrade")

    row = db.execute(
        text(
            "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'company_members' AND column_name = 'is_gross'"
        )
    ).one()
    assert row.data_type == "boolean"
    assert row.is_nullable == "NO"
    assert "false" in row.column_default.lower()


def _audit_rows(db, user, company):
    return db.execute(
        text(
            "SELECT action, actor_user_id, company_id, target_user_id, old_value, new_value, reason, "
            "extra_data, created_at FROM audit_logs "
            "WHERE action = 'member.rates_changed' AND target_user_id = :u AND company_id = :c"
        ),
        {"u": user.id, "c": company.id},
    ).all()


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param({"default_is_gross": True}, True, id="default-true"),
        pytest.param({}, False, id="default-ausente"),
        pytest.param({"default_is_gross": "true"}, False, id="default-no-booleano"),
    ],
)
def test_upgrade_repairs_a_mixed_member_with_the_company_default_and_audits_it(db, settings, expected):
    company = make_company(db, settings=settings)
    company, mixed = _legacy_member(db, MIXED, company=company)
    good_company, good = _legacy_member(db, {"particular": {"base_rate": 5.0, "is_gross": True}})

    _run(db, "upgrade")

    assert _is_gross_of(db, mixed, company) is expected
    assert _rates_of(db, mixed, company) == {
        "particular": {"base_rate": 20.0, "tax_overrides": {}},
        "tutorial": {"base_rate": 100.0},
    }
    rows = _audit_rows(db, mixed, company)
    assert len(rows) == 1
    row = rows[0]
    assert row.actor_user_id is None
    assert row.old_value == {"rates_config": MIXED}
    assert row.new_value == {
        "rates_config": {
            "particular": {"base_rate": 20.0, "is_gross": expected, "tax_overrides": {}},
            "tutorial": {"base_rate": 100.0, "is_gross": expected},
        }
    }
    assert "R-TAR-07" in row.reason
    assert row.extra_data == {}
    assert row.created_at is not None
    # el miembro no mezclado no se toca ni se audita
    assert _is_gross_of(db, good, good_company) is True
    assert _audit_rows(db, good, good_company) == []


def test_upgrade_repair_counts_a_missing_key_as_false_and_audits_one_row_per_mixed_member(db):
    company = make_company(db, settings={"default_is_gross": True})
    mixed_rates = {"a": {"base_rate": 1.0, "is_gross": True}, "b": {"base_rate": 2.0}, "n": 3.0}
    company, first = _legacy_member(db, mixed_rates, company=company)
    company, second = _legacy_member(db, MIXED, company=company)

    _run(db, "upgrade")

    assert _is_gross_of(db, first, company) is True
    assert _rates_of(db, first, company) == {"a": {"base_rate": 1.0}, "b": {"base_rate": 2.0}, "n": 3.0}
    assert len(_audit_rows(db, first, company)) == 1
    assert len(_audit_rows(db, second, company)) == 1
    assert _audit_rows(db, first, company)[0].old_value == {"rates_config": mixed_rates}


def test_downgrade_keeps_the_audit_rows_of_the_repair(db):
    company, mixed = _legacy_member(db, MIXED)
    _run(db, "upgrade")

    _run(db, "downgrade")

    assert len(_audit_rows(db, mixed, company)) == 1


def test_upgrade_all_true_member_gets_column_true_and_entries_lose_the_key(db):
    rates = {
        "particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {"irpf_base": 0.1}},
        "tutorial": {"base_rate": 100.0, "is_gross": True, "extras": {"noche": {"value": 5.0}}},
        "numero": 30.0,
    }
    company, user = _legacy_member(db, rates)

    _run(db, "upgrade")

    assert _is_gross_of(db, user, company) is True
    assert _rates_of(db, user, company) == {
        "particular": {"base_rate": 20.0, "tax_overrides": {"irpf_base": 0.1}},
        "tutorial": {"base_rate": 100.0, "extras": {"noche": {"value": 5.0}}},
        "numero": 30.0,
    }


def test_upgrade_all_false_member_gets_column_false_and_entries_lose_the_key(db):
    company, user = _legacy_member(
        db, {"particular": {"base_rate": 20.0, "is_gross": False}, "tutorial": {"base_rate": 1.0}}
    )

    _run(db, "upgrade")

    assert _is_gross_of(db, user, company) is False
    assert _rates_of(db, user, company) == {"particular": {"base_rate": 20.0}, "tutorial": {"base_rate": 1.0}}


@pytest.mark.parametrize(
    "rates",
    [
        pytest.param({}, id="sin-entradas"),
        pytest.param({"particular": {"base_rate": 20.0}}, id="sin-clave"),
        pytest.param({"particular": 30.0, "texto": "abc"}, id="solo-no-dict"),
    ],
)
def test_upgrade_member_without_entries_or_key_gets_false(db, rates):
    company, user = _legacy_member(db, rates)

    _run(db, "upgrade")

    assert _is_gross_of(db, user, company) is False
    assert _rates_of(db, user, company) == rates


def test_upgrade_member_with_null_rates_config_gets_false(db):
    company, user = _legacy_member(db, {})
    db.execute(
        text("UPDATE company_members SET rates_config = NULL WHERE user_id = :u AND company_id = :c"),
        {"u": user.id, "c": company.id},
    )

    _run(db, "upgrade")

    assert _is_gross_of(db, user, company) is False


def test_upgrade_handles_members_of_different_companies_independently(db):
    gross_company, gross = _legacy_member(db, {"a": {"base_rate": 1.0, "is_gross": True}})
    net_company, net = _legacy_member(db, {"a": {"base_rate": 1.0, "is_gross": False}})

    _run(db, "upgrade")

    assert _is_gross_of(db, gross, gross_company) is True
    assert _is_gross_of(db, net, net_company) is False


# --- criterio 7: los turnos guardados no cambian ---


def test_upgrade_does_not_change_existing_work_logs(db):
    company, user = _legacy_member(db, {"particular": {"base_rate": 20.0, "is_gross": True}})
    snapshot = {
        "rate_applied": {"base_rate": 20.0, "is_gross": True},
        "tax_applied": {"social_security": 0.0648},
        "metadata": {"is_gross": True},
        "display_lines": [{"type": "tax", "code": "social_security", "value": -2.59}],
    }
    log = make_work_log(db, user, company, net_amount=37.41)
    log.gross_amount = Decimal("40.00")
    log.calculation_snapshot = snapshot
    db.flush()
    log_id = log.id

    _run(db, "upgrade")

    db.expire_all()
    stored = db.get(models.WorkLog, log_id)
    assert stored.gross_amount == Decimal("40.00")
    assert stored.net_amount == Decimal("37.41")
    assert stored.calculation_snapshot == snapshot


# --- idempotencia con el script de reparacion ---


def test_upgrade_passes_after_repair_script_unifies_a_mixed_member(db, tmp_path):
    # El script corre ANTES de la migracion: no puede depender de la columna is_gross.
    from scripts import repair_member_is_gross

    company = make_company(db, settings={"default_is_gross": True})
    company, user = _legacy_member(db, MIXED, company=company)

    report = repair_member_is_gross.run(db, apply=True, backup_dir=tmp_path / "backups")
    assert len(report.changes) == 1
    _run(db, "upgrade")

    assert _is_gross_of(db, user, company) is True
    assert _rates_of(db, user, company) == {
        "particular": {"base_rate": 20.0, "tax_overrides": {}},
        "tutorial": {"base_rate": 100.0},
    }


# --- downgrade ---


def test_downgrade_rewrites_is_gross_in_each_entry_from_the_column_and_drops_it(db):
    gross_company, gross = _legacy_member(db, {"a": {"base_rate": 1.0}, "b": {"base_rate": 2.0}, "n": 3.0})
    net_company, net = _legacy_member(db, {"a": {"base_rate": 1.0}})
    _run(db, "upgrade")
    _set_is_gross(db, gross, gross_company, True)
    _set_is_gross(db, net, net_company, False)

    _run(db, "downgrade")

    assert not _has_column(db)
    assert _rates_of(db, gross, gross_company) == {
        "a": {"base_rate": 1.0, "is_gross": True},
        "b": {"base_rate": 2.0, "is_gross": True},
        "n": 3.0,
    }
    assert _rates_of(db, net, net_company) == {"a": {"base_rate": 1.0, "is_gross": False}}


def test_downgrade_member_without_entries_keeps_empty_rates(db):
    company, user = _legacy_member(db, {})
    _run(db, "upgrade")

    _run(db, "downgrade")

    assert _rates_of(db, user, company) == {}


def test_upgrade_then_downgrade_round_trips_a_uniform_member(db):
    original = {
        "particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {"irpf_base": 0.1}},
        "tutorial": {"base_rate": 100.0, "is_gross": True},
    }
    company, user = _legacy_member(db, original)

    _run(db, "upgrade")
    _run(db, "downgrade")

    assert _rates_of(db, user, company) == original
    assert not _has_column(db)
