"""Migracion b7e1a0d1001f (options de tipos de turno a {name, per_unit}, R-TAR-17) sobre PostgreSQL real.

Requiere TEST_DATABASE_URL. Upgrade: options en cadenas pasan a objetos con per_unit False; los extras de
company_members.rates_config pierden per_unit conservando value. Downgrade: options vuelven a cadenas y el
modo por unidad se escribe en los extras segun el tipo de turno de la empresa del miembro.
Los datos se preparan con SQL directo (JSON null, {} o entradas no objeto) y el fixture `db` revierte la
transaccion al final, asi que ni el DDL ni los datos persisten.
"""

import importlib.util
import json
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from tests.factories import make_company, make_member, make_user, make_work_log

pytestmark = pytest.mark.postgres

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "b7e1a0d1001f_worklog_options_per_unit.py"
)
REVISION = "b7e1a0d1001f"
DOWN_REVISION = "0a0005026760"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_b7e1a0d1001f", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(db, step: str):
    module = _load_migration()
    context = MigrationContext.configure(connection=db.connection())
    with Operations.context(context):
        getattr(module, step)()


def _set_company_defs(db, company, value):
    """Fija worklog_definitions con SQL (acepta JSON null, {} o valores no objeto)."""
    db.execute(
        text("UPDATE companies SET worklog_definitions = CAST(:v AS jsonb) WHERE id = :id"),
        {"v": json.dumps(value), "id": company.id},
    )


def _set_rates(db, user, company, value):
    db.execute(
        text("UPDATE company_members SET rates_config = CAST(:v AS jsonb) WHERE user_id = :u AND company_id = :c"),
        {"v": json.dumps(value), "u": user.id, "c": company.id},
    )


def _defs_of(db, company):
    return db.execute(text("SELECT worklog_definitions FROM companies WHERE id = :id"), {"id": company.id}).scalar_one()


def _rates_of(db, user, company):
    return db.execute(
        text("SELECT rates_config FROM company_members WHERE user_id = :u AND company_id = :c"),
        {"u": user.id, "c": company.id},
    ).scalar_one()


def _member_with_rates(db, rates, *, company=None):
    company = company or make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config={})
    _set_rates(db, user, company, rates)
    return company, user


def test_migration_file_declares_expected_revisions():
    module = _load_migration()

    assert module.revision == REVISION
    assert module.down_revision == DOWN_REVISION


# --- upgrade ---


def test_upgrade_turns_string_options_into_objects_with_per_unit_false(db):
    # R-TAR-17: una cadena antigua se lee como fijo
    company = make_company(db)
    _set_company_defs(
        db,
        company,
        {"particular": {"unit": "hours", "label": "Particular", "options": ["dieta", "nocturno"], "is_active": True}},
    )

    _run(db, "upgrade")

    assert _defs_of(db, company) == {
        "particular": {
            "unit": "hours",
            "label": "Particular",
            "options": [{"name": "dieta", "per_unit": False}, {"name": "nocturno", "per_unit": False}],
            "is_active": True,
        }
    }


def test_upgrade_keeps_definitions_already_in_objects_including_per_unit_true(db):
    # R-TAR-17: una definicion ya migrada no cambia, tambien si per_unit es True
    company = make_company(db)
    definicion = {
        "unit": "days",
        "label": "Jornada",
        "options": [{"name": "nocturno", "per_unit": True}, {"name": "dieta", "per_unit": False}],
        "is_active": True,
    }
    _set_company_defs(db, company, {"jornada": definicion})

    _run(db, "upgrade")

    assert _defs_of(db, company) == {"jornada": definicion}


def test_upgrade_handles_mixed_strings_and_objects_in_the_same_company(db):
    # R-TAR-17: cadenas y objetos conviven; solo las cadenas ganan per_unit False
    company = make_company(db)
    _set_company_defs(
        db,
        company,
        {
            "particular": {"unit": "hours", "label": "P", "options": ["dieta", {"name": "nocturno", "per_unit": True}]},
            "evento": {"unit": "fixed", "label": "E", "options": [], "is_active": False},
        },
    )

    _run(db, "upgrade")

    defs = _defs_of(db, company)
    assert defs["particular"]["options"] == [
        {"name": "dieta", "per_unit": False},
        {"name": "nocturno", "per_unit": True},
    ]
    assert defs["evento"] == {"unit": "fixed", "label": "E", "options": [], "is_active": False}


def test_upgrade_drops_per_unit_from_member_extras_keeping_value_and_entry_keys(db):
    # R-TAR-17: el modo sale del tipo; los extras conservan value y el resto de claves de la entrada
    company = make_company(db)
    company, user = _member_with_rates(
        db,
        {
            "particular": {
                "base_rate": 20.0,
                "tax_overrides": {"IRPF": 0.1},
                "extras": {
                    "nocturno": {"value": 1.5, "per_unit": True},
                    "dieta": {"value": 10.0, "per_unit": False},
                },
            }
        },
        company=company,
    )

    _run(db, "upgrade")

    assert _rates_of(db, user, company) == {
        "particular": {
            "base_rate": 20.0,
            "tax_overrides": {"IRPF": 0.1},
            "extras": {"nocturno": {"value": 1.5}, "dieta": {"value": 10.0}},
        }
    }


@pytest.mark.parametrize(
    "defs",
    [
        pytest.param(None, id="json-null"),
        pytest.param({}, id="vacio"),
        pytest.param({"x": "no-dict"}, id="entrada-no-objeto"),
        pytest.param({"x": {"unit": "hours", "label": "X", "options": None}}, id="options-null"),
    ],
)
def test_upgrade_tolerates_null_empty_and_non_object_definitions(db, defs):
    company = make_company(db)
    _set_company_defs(db, company, defs)

    _run(db, "upgrade")

    assert _defs_of(db, company) == defs


@pytest.mark.parametrize(
    "rates",
    [
        pytest.param(None, id="json-null"),
        pytest.param({}, id="vacio"),
        pytest.param({"x": 5}, id="entrada-no-objeto"),
        pytest.param({"x": {"base_rate": 1.0, "extras": None}}, id="extras-null"),
        pytest.param({"x": {"base_rate": 1.0, "extras": "no-dict"}}, id="extras-no-objeto"),
        pytest.param({"x": {"base_rate": 1.0, "extras": {"y": "sin-value"}}}, id="extra-no-objeto"),
    ],
)
def test_upgrade_tolerates_null_empty_and_non_object_rates(db, rates):
    company, user = _member_with_rates(db, rates)

    _run(db, "upgrade")

    assert _rates_of(db, user, company) == rates


def test_upgrade_does_not_touch_work_logs(db):
    # R-TAR-15: los turnos guardados conservan importes y calculation_snapshot
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config={})
    legacy_snapshot = {
        "definition": {"unit": "hours", "label": "P", "options": ["dieta"]},
        "calculations": {"extras": {"dieta": 10.0}},
        "version": "2.3-free-taxes",
    }
    work_log = make_work_log(
        db, user, company, type="particular", net_amount=40.0, extra_data={"opciones": {"dieta": True}}
    )
    db.execute(
        text("UPDATE work_logs SET gross_amount = 47.06, calculation_snapshot = CAST(:s AS jsonb) WHERE id = :id"),
        {"s": json.dumps(legacy_snapshot), "id": work_log.id},
    )
    before = db.execute(
        text("SELECT gross_amount, net_amount, extra_data, calculation_snapshot FROM work_logs WHERE id = :id"),
        {"id": work_log.id},
    ).one()

    _run(db, "upgrade")

    after = db.execute(
        text("SELECT gross_amount, net_amount, extra_data, calculation_snapshot FROM work_logs WHERE id = :id"),
        {"id": work_log.id},
    ).one()
    assert after == before


# --- downgrade ---


def test_downgrade_turns_objects_back_into_strings(db):
    # R-TAR-17: el downgrade devuelve las options al formato de cadenas
    company = make_company(db)
    _set_company_defs(
        db,
        company,
        {
            "particular": {
                "unit": "hours",
                "label": "P",
                "options": [{"name": "dieta", "per_unit": False}, {"name": "nocturno", "per_unit": True}],
                "is_active": True,
            }
        },
    )

    _run(db, "downgrade")

    assert _defs_of(db, company)["particular"]["options"] == ["dieta", "nocturno"]


def test_downgrade_writes_per_unit_into_member_extras_from_the_type_of_the_company(db):
    # R-TAR-17: per_unit true/false segun el modo del plus en el tipo; false si el plus no esta en options
    company = make_company(db)
    _set_company_defs(
        db,
        company,
        {
            "particular": {
                "unit": "hours",
                "label": "P",
                "options": [{"name": "nocturno", "per_unit": True}, {"name": "dieta", "per_unit": False}],
                "is_active": True,
            }
        },
    )
    company, user = _member_with_rates(
        db,
        {
            "particular": {
                "base_rate": 20.0,
                "extras": {
                    "nocturno": {"value": 1.5},
                    "dieta": {"value": 10.0},
                    "otro": {"value": 3.0},
                },
            },
            "tutorial": {"base_rate": 5.0, "extras": {"nocturno": {"value": 2.0}}},
        },
        company=company,
    )

    _run(db, "downgrade")

    assert _rates_of(db, user, company) == {
        "particular": {
            "base_rate": 20.0,
            "extras": {
                "nocturno": {"value": 1.5, "per_unit": True},
                "dieta": {"value": 10.0, "per_unit": False},
                "otro": {"value": 3.0, "per_unit": False},
            },
        },
        # tipo sin definicion en la empresa: el plus se trata como fijo
        "tutorial": {"base_rate": 5.0, "extras": {"nocturno": {"value": 2.0, "per_unit": False}}},
    }


def test_downgrade_tolerates_null_empty_and_non_object_values(db):
    company = make_company(db)
    _set_company_defs(db, company, {"x": "no-dict", "y": {"unit": "hours", "label": "Y", "options": None}})
    company_b, user = _member_with_rates(db, {"x": 5, "y": {"base_rate": 1.0, "extras": None}})

    _run(db, "downgrade")

    assert _defs_of(db, company) == {"x": "no-dict", "y": {"unit": "hours", "label": "Y", "options": None}}
    assert _rates_of(db, user, company_b) == {"x": 5, "y": {"base_rate": 1.0, "extras": None}}


def test_downgrade_does_not_mix_companies_with_same_type_and_plus_but_different_per_unit(db):
    # R-TAR-17: el modo se toma de la empresa del miembro, no de un tipo homonimo de otra empresa
    empresa_a = make_company(db)
    empresa_b = make_company(db)
    _set_company_defs(
        db,
        empresa_a,
        {"particular": {"unit": "hours", "label": "P", "options": [{"name": "nocturno", "per_unit": True}]}},
    )
    _set_company_defs(
        db,
        empresa_b,
        {"particular": {"unit": "hours", "label": "P", "options": [{"name": "nocturno", "per_unit": False}]}},
    )
    rates = {"particular": {"base_rate": 20.0, "extras": {"nocturno": {"value": 1.5}}}}
    _, user_a = _member_with_rates(db, rates, company=empresa_a)
    _, user_b = _member_with_rates(db, rates, company=empresa_b)

    _run(db, "downgrade")

    assert _rates_of(db, user_a, empresa_a)["particular"]["extras"]["nocturno"]["per_unit"] is True
    assert _rates_of(db, user_b, empresa_b)["particular"]["extras"]["nocturno"]["per_unit"] is False


# --- ida y vuelta ---


def test_round_trip_restores_string_options_and_writes_fixed_per_unit(db):
    # R-TAR-17: cadenas -> upgrade -> downgrade devuelve las cadenas y el extra queda como fijo
    company = make_company(db)
    _set_company_defs(db, company, {"jornada": {"unit": "days", "label": "J", "options": ["dieta"], "is_active": True}})
    company, user = _member_with_rates(
        db, {"jornada": {"base_rate": 140.0, "extras": {"dieta": {"value": 15.0}}}}, company=company
    )

    _run(db, "upgrade")
    _run(db, "downgrade")

    assert _defs_of(db, company)["jornada"]["options"] == ["dieta"]
    assert _rates_of(db, user, company) == {
        "jornada": {"base_rate": 140.0, "extras": {"dieta": {"value": 15.0, "per_unit": False}}}
    }


def test_round_trip_keeps_per_unit_true_of_the_type_in_member_extras(db):
    # R-TAR-17: el modo por unidad del tipo sobrevive al ida y vuelta en los extras del miembro
    company = make_company(db)
    _set_company_defs(
        db,
        company,
        {"particular": {"unit": "hours", "label": "P", "options": [{"name": "nocturno", "per_unit": True}]}},
    )
    company, user = _member_with_rates(
        db, {"particular": {"base_rate": 20.0, "extras": {"nocturno": {"value": 1.5}}}}, company=company
    )

    _run(db, "upgrade")
    _run(db, "downgrade")

    assert _rates_of(db, user, company)["particular"]["extras"] == {"nocturno": {"value": 1.5, "per_unit": True}}
