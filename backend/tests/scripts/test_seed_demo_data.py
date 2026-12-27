"""Tests de scripts.seed_demo_data (issue #334).

Verifica la creacion idempotente de monitores y turnos de prueba para la empresa Demo,
el calculo de importes via CreateWorkLogUseCase, el bloqueo en produccion y el modo --dry-run.
"""

from __future__ import annotations

import importlib
from datetime import date, timedelta
from unittest.mock import patch

import models
import pytest
from contracts import (
    RatesConfig,
    WorklogDefinitions,
    validate_allowed_email_domain,
    validate_not_disposable_email,
)
from sqlalchemy import or_, select
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.domain.services.overlap import find_overlaps
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log

from tests.factories import make_company, make_member, make_user, make_work_log

DEMO_INITIAL_DEFINITIONS = {
    "particular": {"unit": "hours", "label": "Clase Particular", "options": [], "is_active": True},
    "colectiva": {"unit": "hours", "label": "Clase Colectiva", "options": [], "is_active": True},
}


@pytest.fixture
def script():
    return importlib.import_module("scripts.seed_demo_data")


@pytest.fixture
def own_session(db, script, monkeypatch):
    # main() cierra su sesion al terminar; aqui se comparte la del test.
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(script.database, "SessionLocal", lambda: db)


def _demo_company(db, *, tax_config: dict | None = None) -> models.Company:
    return make_company(
        db,
        name="Demo",
        tax_config=tax_config if tax_config is not None else {"IRPF": 0.15},
        worklog_definitions=dict(DEMO_INITIAL_DEFINITIONS),
    )


def _snapshot_db(db, company_id) -> tuple[dict, dict, dict]:
    # Issue #676: acotado a la empresa Demo; otros tests/workers comparten la BD en CI y sus datos no deben alterarla.
    db.expire_all()
    member_user_ids = select(models.CompanyMember.user_id).where(models.CompanyMember.company_id == company_id)
    users = {
        str(u.id): (u.email, u.role.value, u.is_active)
        for u in db.query(models.User)
        .filter(or_(models.User.id.in_(member_user_ids), models.User.email.endswith(".demo@example.com")))
        .all()
    }
    members = {
        (str(m.user_id), str(m.company_id)): (m.role.value, m.is_active, m.is_gross, repr(m.rates_config))
        for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).all()
    }
    logs = {
        str(w.id): (
            str(w.user_id),
            str(w.company_id),
            w.type,
            w.start_date,
            w.end_date,
            w.start_time,
            w.end_time,
            float(w.gross_amount),
            float(w.net_amount) if w.net_amount is not None else None,
        )
        for w in db.query(models.WorkLog).filter(models.WorkLog.company_id == company_id).all()
    }
    return users, members, logs


def test_creates_12_worker_monitors_definitions_and_valid_rates(db, script):
    demo = _demo_company(db)

    summary = script.run(db, dry_run=False, reference_date=date(2026, 3, 15))

    assert summary.users_created == 12
    assert summary.memberships_created == 12
    assert summary.worklog_definitions_added == 2
    assert summary.work_logs_created > 0

    db.refresh(demo)
    validated_defs = WorklogDefinitions.model_validate(demo.worklog_definitions)
    units = {defn.unit for defn in validated_defs.root.values() if defn.is_active}
    assert units == {"hours", "days", "fixed"}

    members = (
        db.query(models.CompanyMember)
        .filter(models.CompanyMember.company_id == demo.id)
        .all()
    )
    assert len(members) == 12
    assert all(m.role == models.CompanyRole.worker and m.is_active for m in members)
    assert {m.is_gross for m in members} == {True, False}

    for member in members:
        parsed_rates = RatesConfig.model_validate(member.rates_config)
        assert set(parsed_rates.root.keys()) >= set(validated_defs.root.keys())
        for key, entry in parsed_rates.root.items():
            assert entry.base_rate > 0
            assert "is_gross" not in member.rates_config[key]

    users = (
        db.query(models.User)
        .join(models.CompanyMember, models.CompanyMember.user_id == models.User.id)
        .filter(models.CompanyMember.company_id == demo.id)
        .all()
    )
    assert len(users) == 12
    hashes = set()
    for user in users:
        assert user.role == models.UserRole.user
        assert user.is_active is True
        assert user.email_verified_at is not None
        assert user.email.endswith("@example.com")
        assert validate_allowed_email_domain(user.email) == user.email
        assert validate_not_disposable_email(user.email) == user.email
        assert user.hashed_password
        hashes.add(user.hashed_password)
    assert len(hashes) == 12


@pytest.mark.parametrize(
    ("reference_date", "expected_months"),
    [
        (date(2026, 3, 15), {(2026, 2), (2026, 3)}),
        (date(2026, 1, 15), {(2025, 12), (2026, 1)}),
    ],
)
def test_shifts_cover_two_months_three_units_overlaps_and_midnight(db, script, reference_date, expected_months):
    demo = _demo_company(db)

    script.run(db, dry_run=False, reference_date=reference_date)
    db.refresh(demo)
    defs = demo.worklog_definitions
    logs = db.query(models.WorkLog).filter(models.WorkLog.company_id == demo.id).all()
    assert logs

    assert {(wl.start_date.year, wl.start_date.month) for wl in logs} == expected_months

    for month_tuple in expected_months:
        month_units = {
            defs[wl.type]["unit"]
            for wl in logs
            if (wl.start_date.year, wl.start_date.month) == month_tuple
        }
        assert month_units == {"hours", "days", "fixed"}

    by_user: dict[str, list[dict]] = {}
    for wl in logs:
        by_user.setdefault(str(wl.user_id), []).append(
            {
                "id": str(wl.id),
                "start_date": wl.start_date,
                "end_date": wl.end_date,
                "start_time": wl.start_time,
                "end_time": wl.end_time,
            }
        )
    has_overlap = any(
        bool(find_overlaps(candidate, user_logs))
        for user_logs in by_user.values()
        for candidate in user_logs
    )
    assert has_overlap

    midnight_logs = [
        wl
        for wl in logs
        if defs[wl.type]["unit"] == "hours"
        and wl.start_time is not None
        and wl.end_time is not None
        and wl.start_time > wl.end_time
        and wl.end_date == wl.start_date + timedelta(days=1)
        and float(wl.duration) > 0
    ]
    assert len(midnight_logs) >= 1


def test_amounts_come_from_create_work_log_use_case(db, script, monkeypatch):
    demo = _demo_company(db, tax_config={"IRPF": 0.15})
    original_execute = CreateWorkLogUseCase.execute
    calls = 0

    async def spy_execute(self, *, data: dict):
        nonlocal calls
        calls += 1
        return await original_execute(self, data=data)

    monkeypatch.setattr(CreateWorkLogUseCase, "execute", spy_execute)

    summary = script.run(db, dry_run=False, reference_date=date(2026, 3, 15))

    assert calls == summary.work_logs_created > 0

    db.refresh(demo)
    logs = db.query(models.WorkLog).filter(models.WorkLog.company_id == demo.id).all()
    members_by_user = {
        m.user_id: m
        for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id == demo.id).all()
    }
    seen_units: set[str] = set()
    for wl in logs:
        assert float(wl.gross_amount) > 0
        assert float(wl.net_amount) > 0
        assert float(wl.gross_amount) > float(wl.net_amount)
        assert float(wl.duration) > 0
        assert wl.calculation_snapshot["version"] == "2.3-free-taxes"

        unit = demo.worklog_definitions[wl.type]["unit"]
        if unit not in seen_units:
            seen_units.add(unit)
            member = members_by_user[wl.user_id]
            expected = calculate_work_log(
                {
                    "start_date": wl.start_date,
                    "end_date": wl.end_date,
                    "start_time": wl.start_time,
                    "end_time": wl.end_time,
                    "extra_data": wl.extra_data or {},
                },
                demo.worklog_definitions[wl.type],
                member.rates_config[wl.type],
                demo.tax_config,
                is_gross=bool(member.is_gross),
            )
            assert float(wl.gross_amount) == expected["gross_amount"]
            assert float(wl.net_amount) == expected["net_amount"]
            assert float(wl.duration) == expected["duration"]

    assert seen_units == {"hours", "days", "fixed"}


def test_demo_jornada_declares_dieta_as_fixed_option_and_members_only_carry_value(db, script):
    # R-TAR-17: el modo del plus vive en las options del tipo; la tarifa del miembro solo lleva value
    demo = _demo_company(db)

    script.run(db, dry_run=False, reference_date=date(2026, 3, 15))

    db.refresh(demo)
    assert demo.worklog_definitions["jornada"]["options"] == [{"name": "dieta", "per_unit": False}]
    members = db.query(models.CompanyMember).filter(models.CompanyMember.company_id == demo.id).all()
    assert members
    for member in members:
        assert member.rates_config["jornada"]["extras"] == {"dieta": {"value": 15.0}}


def test_idempotent_second_run_does_not_duplicate(db, script):
    demo = _demo_company(db)

    first = script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    snap_after_first = _snapshot_db(db, demo.id)
    second = script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    snap_after_second = _snapshot_db(db, demo.id)

    assert first.users_created == 12
    assert first.memberships_created == 12
    assert first.work_logs_created > 0
    # La instantanea acotada no puede estar vacia: la igualdad pasaria sin comprobar nada.
    assert len(snap_after_first[1]) == 12
    assert len(snap_after_first[2]) == first.work_logs_created

    assert second.worklog_definitions_added == 0
    assert second.users_created == 0
    assert second.memberships_created == 0
    assert second.rates_updated == 0
    assert second.work_logs_created == 0
    assert snap_after_second == snap_after_first


def test_idempotent_snapshot_ignores_data_of_other_companies(db, script):
    # Issue #676: la instantanea de idempotencia (#334) solo mira la empresa Demo;
    # datos de otra empresa confirmados entre dos ejecuciones no deben alterarla.
    demo = _demo_company(db)
    script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    snap_before = _snapshot_db(db, demo.id)

    other = make_company(
        db,
        name="Escuela Ajena",
        tax_config={"IRPF": 0.12},
        worklog_definitions={"clase": {"unit": "hours", "label": "Clase", "options": [], "is_active": True}},
    )
    other_user = make_user(db)
    make_member(
        db,
        other_user,
        other,
        rates_config={"clase": {"base_rate": 35.0, "tax_overrides": {}}},
        is_gross=False,
    )
    make_work_log(db, other_user, other, type="clase", start_date=date(2026, 3, 10), end_date=date(2026, 3, 10))

    script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    snap_after = _snapshot_db(db, demo.id)

    assert snap_after == snap_before


def test_only_touches_demo_company_leaves_other_company_untouched(db, script):
    demo = _demo_company(db)
    other = make_company(
        db,
        name="Escuela Real",
        tax_config={"IRPF": 0.12},
        worklog_definitions={"clase": {"unit": "hours", "label": "Clase", "options": [], "is_active": True}},
    )
    other_user = make_user(db)
    other_rates = {"clase": {"base_rate": 35.0, "tax_overrides": {}}}
    make_member(db, other_user, other, rates_config=other_rates, is_gross=False)
    make_work_log(db, other_user, other, type="clase", start_date=date(2026, 3, 10), end_date=date(2026, 3, 10))

    other_before = (
        other.name,
        dict(other.tax_config),
        dict(other.worklog_definitions),
        [
            (str(m.user_id), m.role.value, m.is_active, m.is_gross, repr(m.rates_config))
            for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id == other.id).all()
        ],
        [
            (str(w.id), str(w.user_id), w.type, w.start_date, float(w.gross_amount))
            for w in db.query(models.WorkLog).filter(models.WorkLog.company_id == other.id).all()
        ],
    )

    script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    db.expire_all()
    other_reloaded = db.get(models.Company, other.id)
    other_after = (
        other_reloaded.name,
        dict(other_reloaded.tax_config),
        dict(other_reloaded.worklog_definitions),
        [
            (str(m.user_id), m.role.value, m.is_active, m.is_gross, repr(m.rates_config))
            for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id == other.id).all()
        ],
        [
            (str(w.id), str(w.user_id), w.type, w.start_date, float(w.gross_amount))
            for w in db.query(models.WorkLog).filter(models.WorkLog.company_id == other.id).all()
        ],
    )

    assert other_after == other_before
    assert db.query(models.CompanyMember).filter(models.CompanyMember.company_id != demo.id).count() == 1
    assert db.query(models.WorkLog).filter(models.WorkLog.company_id != demo.id).count() == 1


@pytest.mark.parametrize("env_value", ["production", "prod", "PRODUCTION", " Prod "])
def test_refuses_production_environment(db, script, monkeypatch, capsys, env_value):
    demo = _demo_company(db)
    before = _snapshot_db(db, demo.id)
    monkeypatch.setenv("ENVIRONMENT", env_value)

    with pytest.raises(RuntimeError):
        script.run(db, dry_run=False, reference_date=date(2026, 3, 15))

    code = script.main([])
    captured = capsys.readouterr()

    assert code != 0
    assert "[ERROR]" in captured.err
    assert _snapshot_db(db, demo.id) == before


def test_dry_run_counts_without_writing(db, script):
    demo = _demo_company(db)
    defs_before = dict(demo.worklog_definitions)
    snap_before = _snapshot_db(db, demo.id)

    dry = script.run(db, dry_run=True, reference_date=date(2026, 3, 15))

    db.refresh(demo)
    assert dict(demo.worklog_definitions) == defs_before
    assert _snapshot_db(db, demo.id) == snap_before
    assert dry.users_created == 12
    assert dry.memberships_created == 12
    assert dry.worklog_definitions_added == 2
    assert dry.work_logs_created > 0
    assert dry.overlaps_created > 0
    assert dry.midnight_work_logs_created > 0

    real = script.run(db, dry_run=False, reference_date=date(2026, 3, 15))
    assert real.users_created == dry.users_created
    assert real.memberships_created == dry.memberships_created
    assert real.worklog_definitions_added == dry.worklog_definitions_added
    assert real.work_logs_created == dry.work_logs_created


def test_generates_runtime_passwords_and_sends_no_welcome_email(db, script, monkeypatch):
    _demo_company(db)
    token_calls = 0
    real_token_urlsafe = script.secrets.token_urlsafe

    def spy_token_urlsafe(nbytes: int = 32) -> str:
        nonlocal token_calls
        token_calls += 1
        return real_token_urlsafe(nbytes)

    monkeypatch.setattr(script.secrets, "token_urlsafe", spy_token_urlsafe)
    with patch("fastapi_mail.FastMail.send_message", side_effect=AssertionError("No debe enviar correos")):
        script.run(db, dry_run=False, reference_date=date(2026, 3, 15))

    assert token_calls >= 12


def test_main_cli_dry_run_apply_and_missing_demo(db, script, own_session, capsys):
    assert script.main([]) == 1
    assert "[ERROR]" in capsys.readouterr().err

    demo = _demo_company(db)
    snap_before = _snapshot_db(db, demo.id)

    assert script.main(["--dry-run"]) == 0
    out_dry = capsys.readouterr().out
    assert "--dry-run" in out_dry
    assert _snapshot_db(db, demo.id) == snap_before

    assert script.main([]) == 0
    assert _snapshot_db(db, demo.id) != snap_before
    snap_after = _snapshot_db(db, demo.id)

    assert script.main([]) == 0
    assert _snapshot_db(db, demo.id) == snap_after
