"""Tests de scripts.repair_member_is_gross (R-TAR-07, issue #116; SQLite, fixtures de tests/conftest.py).

El script prepara la migracion b7e1a0d10016: un miembro "mezclado" (entre sus entradas dict de
rates_config, `entry.get("is_gross") is True` toma ambos valores; sin clave cuenta como False) se
unifica con el `default_is_gross` de su empresa. Los backups se escriben en tmp_path, fuera del repo.

El modulo se importa dentro de cada test (fixture `script`): asi un script ausente no impide recoger
el resto de pruebas.
"""

import importlib
import json
import os
import stat

import audit
import models
import pytest
from scripts.repair_common import BACKEND_DIR, RepairReport
from sqlalchemy.exc import OperationalError

from tests.factories import make_company, make_member, make_user

pytestmark = pytest.mark.skipif(
    bool(os.getenv("TEST_DATABASE_URL")),
    reason="el script se prueba con SQLite; la migracion tiene su propio test marcado postgres",
)

ACTION = "member.rates_changed"

MIXED = {
    "particular": {"base_rate": 20.0, "is_gross": True, "tax_overrides": {}},
    "tutorial": {"base_rate": 100.0, "is_gross": False, "extras": {"noche": {"value": 5.0}}},
    "grupo": {"base_rate": 50.0},  # sin clave: cuenta como False
}


@pytest.fixture
def script():
    return importlib.import_module("scripts.repair_member_is_gross")


def _company(db, default_is_gross=None, *, raw_settings=None):
    settings = raw_settings if raw_settings is not None else {}
    if default_is_gross is not None:
        settings = {"default_is_gross": default_is_gross}
    return make_company(db, settings=settings)


def _member(db, company, rates, *, is_active=True):
    return make_member(db, make_user(db), company, rates_config=rates, is_active=is_active)


def _rates_of(db, member):
    db.expire_all()
    return db.get(models.CompanyMember, (member.user_id, member.company_id)).rates_config


def _snapshot(db):
    db.expire_all()
    return {(str(m.user_id), str(m.company_id)): repr(m.rates_config) for m in db.query(models.CompanyMember).all()}


def _audit(db):
    db.expire_all()
    return db.query(models.AuditLog).filter(models.AuditLog.action == ACTION).all()


def _flags(rates):
    return {tipo: entry.get("is_gross") for tipo, entry in rates.items() if isinstance(entry, dict)}


def _files(directory):
    return sorted(directory.glob("*.json"))


def test_topic_is_declared(script):
    assert isinstance(script.TOPIC, str) and script.TOPIC


# --- deteccion de miembros mezclados ---


def test_dry_run_reports_one_change_per_mixed_member_and_writes_nothing(db, tmp_path, script):
    company = _company(db, True)
    member = _member(db, company, MIXED)
    before = _snapshot(db)
    backup = tmp_path / "backups"

    report = script.run(db, apply=False, backup_dir=backup)

    assert isinstance(report, RepairReport)
    assert len(report.changes) == 1
    change = report.changes[0]
    assert change["company_id"] == str(company.id)
    assert change["user_id"] == str(member.user_id)
    assert change["default_is_gross"] is True
    # valores por tipo (el nombre de la clave lo fija la implementacion)
    assert any(value == {"particular": True, "tutorial": False, "grupo": False} for value in change.values())
    assert report.backup_files == []
    assert report.exit_code() == 0
    assert _snapshot(db) == before
    assert _audit(db) == []
    assert not backup.exists()


@pytest.mark.parametrize(
    "rates",
    [
        pytest.param({"a": {"base_rate": 1.0, "is_gross": True}, "b": {"base_rate": 2.0, "is_gross": True}}, id="todo-true"),
        pytest.param({"a": {"base_rate": 1.0, "is_gross": False}, "b": {"base_rate": 2.0}}, id="false-y-sin-clave"),
        pytest.param({"a": {"base_rate": 1.0}, "b": {"base_rate": 2.0}}, id="sin-clave"),
        pytest.param({"a": {"base_rate": 1.0, "is_gross": True}}, id="una-entrada"),
        pytest.param({}, id="sin-entradas"),
        pytest.param({"a": {"base_rate": 1.0, "is_gross": True}, "b": 30.0, "c": "texto", "d": [1]}, id="no-dict-ignoradas"),
        pytest.param({"a": {"is_gross": "true"}, "b": {"is_gross": False}}, id="cadena-cuenta-como-false"),
        pytest.param({"a": {"is_gross": 1}, "b": {"is_gross": None}}, id="no-bool-cuenta-como-false"),
    ],
)
def test_uniform_members_are_not_changes(db, tmp_path, script, rates):
    company = _company(db, True)
    member = _member(db, company, rates)
    backup = tmp_path / "backups"

    report = script.run(db, apply=True, backup_dir=backup)

    assert report.changes == []
    assert report.backup_files == []
    assert _rates_of(db, member) == rates
    assert _audit(db) == []


def test_member_with_null_rates_config_is_ignored(db, tmp_path, script):
    company = _company(db, True)
    member = _member(db, company, {})
    member.rates_config = None
    db.commit()

    report = script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert report.changes == []


# --- apply ---


@pytest.mark.parametrize("default, expected", [(True, True), (False, False), (None, False)])
def test_apply_sets_company_default_in_every_dict_entry(db, tmp_path, script, default, expected):
    company = _company(db, default)
    member = _member(db, company, {**MIXED, "numero": 30.0})

    report = script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert len(report.changes) == 1
    after = _rates_of(db, member)
    assert _flags(after) == {"particular": expected, "tutorial": expected, "grupo": expected}
    assert all(entry["is_gross"] is expected for entry in after.values() if isinstance(entry, dict))
    # el resto de la entrada y las entradas no dict quedan intactos
    assert after["numero"] == 30.0
    assert after["particular"]["base_rate"] == 20.0
    assert after["tutorial"]["extras"] == {"noche": {"value": 5.0}}
    assert after["grupo"] == {"base_rate": 50.0, "is_gross": expected}


@pytest.mark.parametrize("settings", [{"default_is_gross": "true"}, {"default_is_gross": 1}, {"otra": 1}])
def test_non_boolean_company_default_counts_as_false(db, tmp_path, script, settings):
    company = _company(db, raw_settings=settings)
    member = _member(db, company, MIXED)

    report = script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert report.changes[0]["default_is_gross"] is False
    assert set(_flags(_rates_of(db, member)).values()) == {False}


def test_each_member_gets_the_default_of_its_own_company(db, tmp_path, script):
    gross_company = _company(db, True)
    net_company = _company(db, False)
    in_gross = _member(db, gross_company, MIXED)
    in_net = _member(db, net_company, MIXED)

    report = script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert len(report.changes) == 2
    assert set(_flags(_rates_of(db, in_gross)).values()) == {True}
    assert set(_flags(_rates_of(db, in_net)).values()) == {False}


def test_inactive_mixed_member_is_also_repaired(db, tmp_path, script):
    company = _company(db, True)
    member = _member(db, company, MIXED, is_active=False)

    report = script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert len(report.changes) == 1
    assert set(_flags(_rates_of(db, member)).values()) == {True}


def test_apply_does_not_touch_uniform_members_next_to_mixed_ones(db, tmp_path, script):
    company = _company(db, True)
    uniform_rates = {"a": {"base_rate": 1.0, "is_gross": False}, "b": {"base_rate": 2.0}}
    uniform = _member(db, company, uniform_rates)
    mixed = _member(db, company, MIXED)

    script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert _rates_of(db, uniform) == uniform_rates
    assert set(_flags(_rates_of(db, mixed)).values()) == {True}


def test_apply_does_not_change_the_member_is_gross_column(db, tmp_path, script):
    company = _company(db, True)
    member = _member(db, company, MIXED)
    db.refresh(member)
    column_before = member.is_gross

    script.run(db, apply=True, backup_dir=tmp_path / "backups")

    db.expire_all()
    assert db.get(models.CompanyMember, (member.user_id, member.company_id)).is_gross is column_before


# --- auditoria (R-TAR-07, R-AUD-20) ---


def test_apply_records_one_audit_per_member_with_before_and_after(db, tmp_path, script):
    company = _company(db, True)
    first = _member(db, company, MIXED)
    second = _member(db, company, {"x": {"base_rate": 1.0, "is_gross": True}, "y": {"base_rate": 2.0}})
    before = {first.user_id: _rates_of(db, first), second.user_id: _rates_of(db, second)}

    script.run(db, apply=True, backup_dir=tmp_path / "backups")

    rows = {row.target_user_id: row for row in _audit(db)}
    assert set(rows) == {first.user_id, second.user_id}
    for member in (first, second):
        row = rows[member.user_id]
        assert row.actor_user_id is None
        assert row.company_id == company.id
        assert row.old_value == {"rates_config": before[member.user_id]}
        assert row.new_value == {"rates_config": _rates_of(db, member)}
        assert "R-TAR-07" in (row.reason or "")


def test_dry_run_records_no_audit(db, tmp_path, script):
    company = _company(db, True)
    _member(db, company, MIXED)

    script.run(db, apply=False, backup_dir=tmp_path / "backups")

    assert _audit(db) == []


def test_apply_is_a_single_transaction_audit_failure_rolls_back_everything(db, tmp_path, script, monkeypatch):
    company = _company(db, True)
    first = _member(db, company, MIXED)
    second = _member(db, company, MIXED)
    before = _snapshot(db)
    calls = {"n": 0}
    real = audit.record_audit

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OperationalError("INSERT", {}, Exception("fallo simulado"))
        return real(*args, **kwargs)

    monkeypatch.setattr(audit, "record_audit", flaky)

    with pytest.raises(OperationalError):
        script.run(db, apply=True, backup_dir=tmp_path / "backups")

    assert _snapshot(db) == before
    assert _audit(db) == []
    assert _rates_of(db, first) == MIXED and _rates_of(db, second) == MIXED


# --- backups ---


def test_apply_writes_private_backup_outside_the_repo(db, tmp_path, script):
    company = _company(db, True)
    member = _member(db, company, MIXED)
    backup = tmp_path / "backups"

    report = script.run(db, apply=True, backup_dir=backup)

    files = _files(backup)
    assert len(files) >= 1
    assert set(report.backup_files) == set(files)
    for path in files:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert path.parent == backup.resolve()
        assert BACKEND_DIR not in path.parents
    assert stat.S_IMODE(backup.stat().st_mode) == 0o700
    # el backup conserva el estado previo del miembro mezclado
    text = "".join(path.read_text(encoding="utf-8") for path in files)
    assert str(member.user_id) in text
    assert json.loads(files[0].read_text(encoding="utf-8"))


def test_apply_with_changes_and_without_backup_dir_fails_and_writes_nothing(db, script):
    company = _company(db, True)
    member = _member(db, company, MIXED)

    with pytest.raises(SystemExit):
        script.run(db, apply=True, backup_dir=None)

    assert _rates_of(db, member) == MIXED
    assert _audit(db) == []


def test_apply_refuses_backup_dir_inside_the_repo(db, script):
    inside = BACKEND_DIR / "tests" / "scripts" / "backup_no_permitido"
    company = _company(db, True)
    member = _member(db, company, MIXED)

    with pytest.raises(SystemExit):
        script.run(db, apply=True, backup_dir=inside)

    assert not inside.exists()
    assert _rates_of(db, member) == MIXED


# --- idempotencia ---


def test_second_run_has_no_changes_and_creates_no_audit(db, tmp_path, script):
    company = _company(db, True)
    _member(db, company, MIXED)
    backup = tmp_path / "backups"

    first = script.run(db, apply=True, backup_dir=backup)
    after_first = _snapshot(db)
    audits_after_first = len(_audit(db))
    second = script.run(db, apply=True, backup_dir=backup)

    assert len(first.changes) == 1
    assert second.changes == []
    assert second.backup_files == []
    assert _snapshot(db) == after_first
    assert len(_audit(db)) == audits_after_first == 1


# --- main ---


@pytest.fixture
def own_session(db, script, monkeypatch):
    # main() cierra su sesion al terminar; aqui se comparte la del test, asi que el close no hace nada.
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(script.database, "SessionLocal", lambda: db)


def test_main_dry_run_is_default_and_returns_2_with_pending_members(db, tmp_path, script, own_session, capsys):
    company = _company(db, True)
    member = _member(db, company, MIXED)
    backup = tmp_path / "backups"

    code = script.main(["--backup-dir", str(backup)])

    assert code == 2
    assert "--dry-run" in capsys.readouterr().out
    assert _rates_of(db, member) == MIXED
    assert not backup.exists()


def test_main_returns_0_when_nothing_is_pending(db, tmp_path, script, own_session):
    company = _company(db, True)
    _member(db, company, {"a": {"base_rate": 1.0, "is_gross": True}})

    assert script.main(["--apply", "--backup-dir", str(tmp_path / "backups")]) == 0


def test_main_apply_repairs_and_returns_0(db, tmp_path, script, own_session):
    company = _company(db, True)
    member = _member(db, company, MIXED)

    code = script.main(["--apply", "--backup-dir", str(tmp_path / "backups")])

    assert code == 0
    assert set(_flags(_rates_of(db, member)).values()) == {True}


def test_main_apply_without_backup_dir_returns_1(db, script, own_session, monkeypatch):
    monkeypatch.delenv("REPAIR_BACKUP_DIR", raising=False)
    company = _company(db, True)
    member = _member(db, company, MIXED)

    assert script.main(["--apply"]) == 1
    assert _rates_of(db, member) == MIXED


def test_main_returns_1_when_the_database_fails(db, tmp_path, script, own_session, monkeypatch):
    def boom(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("base de datos caida"))

    monkeypatch.setattr(script, "run", boom)

    assert script.main(["--backup-dir", str(tmp_path / "backups")]) == 1
