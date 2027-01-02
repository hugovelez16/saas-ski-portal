"""Tests de scripts.seed_managed_company (issue #494).

Verifica la creacion idempotente de la empresa gestionada de prueba (1 manager, 3 workers,
turnos de tres unidades en el mes de referencia), el calculo de importes via
CreateWorkLogUseCase, el bloqueo en produccion, el modo --dry-run, la proteccion frente a
empresas homonimas no gestionadas y el contrato de salida de main() para las credenciales.

Las contrasenas se generan en runtime (fixture/script) y nunca aparecen como literales.
"""

from __future__ import annotations

import importlib
import logging
from datetime import date

import auth
import models
import pytest
from sqlalchemy import func, or_, select
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase

from tests.factories import make_company, make_member, make_user, make_work_log

REFERENCE_DATE = date(2026, 3, 15)


@pytest.fixture
def script():
    return importlib.import_module("scripts.seed_managed_company")


@pytest.fixture
def own_session(db, script, monkeypatch):
    # main() cierra su sesion al terminar; aqui se comparte la del test.
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(script.database, "SessionLocal", lambda: db)


@pytest.fixture(autouse=True)
def _no_deploy_env(monkeypatch):
    # El entorno del desarrollador no debe bloquear los tests; el caso prod se prueba explicitamente.
    monkeypatch.delenv("DEPLOY_ENV", raising=False)


def _managed_company(db, script) -> models.Company | None:
    return db.query(models.Company).filter(models.Company.name == script.COMPANY_NAME).first()


def _snapshot_db(db, script) -> tuple[dict, dict, dict, dict]:
    # Issue #682: acotado a la empresa gestionada y a sus usuarios; otros workers comparten la BD en CI.
    db.expire_all()
    managed_ids = select(models.Company.id).where(models.Company.name == script.COMPANY_NAME)
    member_user_ids = select(models.CompanyMember.user_id).where(models.CompanyMember.company_id.in_(managed_ids))
    template_emails = [p.email.strip().lower() for p in script.PEOPLE]
    companies = {
        str(c.id): (
            c.name,
            c.is_managed,
            c.is_active,
            repr(c.tax_config),
            repr(c.worklog_definitions),
            repr(c.settings),
        )
        for c in db.query(models.Company).filter(models.Company.id.in_(managed_ids)).all()
    }
    users = {
        str(u.id): (u.email, u.role.value, u.is_active, u.hashed_password, repr(u.email_verified_at))
        for u in db.query(models.User)
        .filter(
            or_(
                models.User.id.in_(member_user_ids),
                func.lower(models.User.email).in_(template_emails),
            )
        )
        .all()
    }
    members = {
        (str(m.user_id), str(m.company_id)): (m.role.value, m.is_active, m.is_gross, repr(m.rates_config))
        for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id.in_(managed_ids)).all()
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
            float(w.gross_amount) if w.gross_amount is not None else None,
            float(w.net_amount) if w.net_amount is not None else None,
        )
        for w in db.query(models.WorkLog).filter(models.WorkLog.company_id.in_(managed_ids)).all()
    }
    return companies, users, members, logs


# Criterio 1: empresa gestionada, miembros, usuarios, turnos y unidades.
def test_creates_managed_company_with_members_users_and_worklogs(db, script, monkeypatch):
    original_execute = CreateWorkLogUseCase.execute
    calls = 0

    async def spy_execute(self, *, data: dict):
        nonlocal calls
        calls += 1
        return await original_execute(self, data=data)

    monkeypatch.setattr(CreateWorkLogUseCase, "execute", spy_execute)

    summary = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)

    assert summary.dry_run is False
    assert summary.companies_created == 1
    assert summary.users_created == 4
    assert summary.memberships_created == 4
    assert summary.work_logs_created > 0

    company = _managed_company(db, script)
    assert company is not None
    # R-EMP-03: la empresa gestionada se marca con is_managed.
    assert company.is_managed is True
    assert company.is_active is True

    members = db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company.id).all()
    assert len(members) == 4
    assert all(m.is_active for m in members)
    roles = sorted(m.role.value for m in members)
    assert roles == ["manager", "worker", "worker", "worker"]

    users = (
        db.query(models.User)
        .join(models.CompanyMember, models.CompanyMember.user_id == models.User.id)
        .filter(models.CompanyMember.company_id == company.id)
        .all()
    )
    assert len(users) == 4
    for user in users:
        assert user.is_active is True
        assert user.email_verified_at is not None
        # R-ACC-69: los usuarios de prueba usan solo dominios de ejemplo.
        assert user.email.endswith("@example.com")

    logs = db.query(models.WorkLog).filter(models.WorkLog.company_id == company.id).all()
    assert logs
    # Todos los turnos caen en el mes de referencia.
    assert {(wl.start_date.year, wl.start_date.month) for wl in logs} == {(2026, 3)}

    # Las tres unidades estan presentes (unidad en company.worklog_definitions[log.type]["unit"]).
    units_used = {company.worklog_definitions[wl.type]["unit"] for wl in logs}
    assert units_used == {"hours", "days", "fixed"}

    # Importes calculados via CreateWorkLogUseCase, uno por turno.
    assert calls == summary.work_logs_created
    for wl in logs:
        assert float(wl.gross_amount) > 0


# Criterio 2: credenciales unicas, verificables contra el hash y ausentes de logs.
# CLAUDE.md regla 9: las credenciales de prueba no aparecen en logs ni en literales.
def test_credentials_are_unique_verify_against_hash_and_stay_out_of_logs(db, script, caplog):
    caplog.set_level(logging.DEBUG)
    received: list[list[tuple[str, str]]] = []

    script.run(
        db,
        dry_run=False,
        reference_date=REFERENCE_DATE,
        on_credentials=lambda creds: received.append(list(creds)),
    )

    assert len(received) == 1
    credentials = received[0]
    assert len(credentials) == 4

    passwords = [password for _, password in credentials]
    assert len(set(passwords)) == 4

    for email, password in credentials:
        user = db.query(models.User).filter(models.User.email == email).one()
        assert auth.verify_password(password, user.hashed_password) is True

    for password in passwords:
        assert password not in caplog.text
        assert all(password not in record.getMessage() for record in caplog.records)


# Criterio 2 (borde): on_credentials no se llama en dry_run ni si no se crea ningun usuario.
def test_on_credentials_not_called_on_dry_run_or_when_nothing_created(db, script):
    calls: list = []

    script.run(db, dry_run=True, reference_date=REFERENCE_DATE, on_credentials=calls.append)
    assert calls == []

    script.run(db, dry_run=False, reference_date=REFERENCE_DATE, on_credentials=calls.append)
    assert len(calls) == 1

    script.run(db, dry_run=False, reference_date=REFERENCE_DATE, on_credentials=calls.append)
    assert len(calls) == 1


# Criterio 3: idempotencia. La segunda ejecucion no crea nada ni cambia la BD.
def test_second_run_creates_nothing_and_keeps_snapshot(db, script):
    first = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    snap_after_first = _snapshot_db(db, script)

    second = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    snap_after_second = _snapshot_db(db, script)

    assert first.companies_created == 1
    assert first.users_created == 4
    assert first.work_logs_created > 0

    assert second.companies_created == 0
    assert second.users_created == 0
    assert second.memberships_created == 0
    assert second.worklog_definitions_added == 0
    assert second.work_logs_created == 0
    assert snap_after_second == snap_after_first


# Issue #682: la instantanea se limita a la empresa gestionada; datos ajenos creados entre ejecuciones no la alteran.
def test_second_run_ignores_writes_from_other_company_between_runs(db, script):
    first = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    assert first.companies_created == 1
    snap_before_foreign_writes = _snapshot_db(db, script)

    other = make_company(db, name="Escuela Ajena de Prueba", tax_config={"IRPF": 0.12})
    other_user = make_user(db)
    make_member(db, other_user, other, rates_config={"clase": {"base_rate": 35.0, "tax_overrides": {}}}, is_gross=False)
    make_work_log(db, other_user, other, type="particular", start_date=date(2026, 3, 10), end_date=date(2026, 3, 10))
    make_user(db)  # usuario sin membresia

    second = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)

    assert second.companies_created == 0
    assert second.users_created == 0
    assert second.memberships_created == 0
    assert second.work_logs_created == 0
    assert _snapshot_db(db, script) == snap_before_foreign_writes


# Criterio 4: no toca otra empresa con miembro y turno propios.
def test_does_not_touch_other_company(db, script):
    other = make_company(
        db,
        name="Escuela Real",
        tax_config={"IRPF": 0.12},
        worklog_definitions={"clase": {"unit": "hours", "label": "Clase", "options": [], "is_active": True}},
    )
    other_user = make_user(db)
    make_member(db, other_user, other, rates_config={"clase": {"base_rate": 35.0, "tax_overrides": {}}}, is_gross=False)
    make_work_log(db, other_user, other, type="clase", start_date=date(2026, 3, 10), end_date=date(2026, 3, 10))

    def other_state():
        db.expire_all()
        reloaded = db.get(models.Company, other.id)
        return (
            reloaded.name,
            reloaded.is_managed,
            repr(reloaded.tax_config),
            repr(reloaded.worklog_definitions),
            [
                (str(m.user_id), m.role.value, m.is_active, m.is_gross, repr(m.rates_config))
                for m in db.query(models.CompanyMember).filter(models.CompanyMember.company_id == other.id).all()
            ],
            [
                (str(w.id), str(w.user_id), w.type, w.start_date, float(w.gross_amount or 0))
                for w in db.query(models.WorkLog).filter(models.WorkLog.company_id == other.id).all()
            ],
        )

    before = other_state()
    script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    assert other_state() == before

    # La empresa gestionada no reutiliza ni reasigna los datos de la otra empresa.
    managed = _managed_company(db, script)
    assert managed is not None and managed.id != other.id
    assert db.query(models.CompanyMember).filter(models.CompanyMember.company_id == other.id).count() == 1
    assert db.query(models.WorkLog).filter(models.WorkLog.company_id == other.id).count() == 1


# Criterio 5: produccion rechazada sin escribir (run lanza RuntimeError; main devuelve error).
@pytest.mark.parametrize("env_value", ["production", "prod", "PRODUCTION", " Prod "])
def test_refuses_production_environment_without_writing(db, script, monkeypatch, capsys, own_session, env_value):
    before = _snapshot_db(db, script)
    monkeypatch.setenv("ENVIRONMENT", env_value)

    with pytest.raises(RuntimeError):
        script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    assert _snapshot_db(db, script) == before

    code = script.main([])
    captured = capsys.readouterr()

    assert code != 0
    assert "[ERROR]" in captured.err
    assert _snapshot_db(db, script) == before


# Criterio 6: dry_run no escribe, tambien sobre BD vacia, y sus contadores coinciden con la real.
def test_dry_run_on_empty_database_writes_nothing_and_counts_match(db, script):
    # Issue #715: datos ajenos (otra empresa, usuario sin membresia, membresia y turno) en una BD compartida
    # no deben alterar el conteo ni el dry-run.
    other = make_company(db, name="Escuela Ajena de Prueba", tax_config={"IRPF": 0.12})
    other_user = make_user(db)
    make_member(db, other_user, other, rates_config={"clase": {"base_rate": 35.0, "tax_overrides": {}}}, is_gross=False)
    make_work_log(db, other_user, other, type="particular", start_date=date(2026, 3, 10), end_date=date(2026, 3, 10))

    assert _snapshot_db(db, script) == ({}, {}, {}, {})

    dry = script.run(db, dry_run=True, reference_date=REFERENCE_DATE)

    assert dry.dry_run is True
    assert _snapshot_db(db, script) == ({}, {}, {}, {})
    assert dry.companies_created == 1
    assert dry.users_created == 4
    assert dry.memberships_created == 4
    assert dry.work_logs_created > 0

    real = script.run(db, dry_run=False, reference_date=REFERENCE_DATE)

    assert real.dry_run is False
    assert real.companies_created == dry.companies_created
    assert real.users_created == dry.users_created
    assert real.memberships_created == dry.memberships_created
    assert real.worklog_definitions_added == dry.worklog_definitions_added
    assert real.work_logs_created == dry.work_logs_created


# Criterio 7: empresa homonima no gestionada (o duplicada) falla sin modificarla.
@pytest.mark.parametrize("scenario", ["unmanaged_homonym", "duplicated_name"])
def test_homonym_company_fails_without_modifying_it(db, script, scenario):
    if scenario == "unmanaged_homonym":
        make_company(db, name=script.COMPANY_NAME, is_managed=False, tax_config={"IRPF": 0.1})
    else:
        make_company(db, name=script.COMPANY_NAME, is_managed=True)
        make_company(db, name=script.COMPANY_NAME, is_managed=True)

    before = _snapshot_db(db, script)

    with pytest.raises(ValueError):
        script.run(db, dry_run=False, reference_date=REFERENCE_DATE)

    assert _snapshot_db(db, script) == before


# Criterio 8: contrato de main() con --dry-run y con ejecucion real.
def test_main_dry_run_writes_nothing_and_returns_zero(db, script, own_session, capsys):
    before = _snapshot_db(db, script)

    code = script.main(["--dry-run"])

    assert code == 0
    assert _snapshot_db(db, script) == before


def test_main_apply_prints_each_credential_once_and_second_run_prints_none(db, script, own_session, capsys):
    assert script.main([]) == 0
    first_out = capsys.readouterr().out

    users = (
        db.query(models.User)
        .join(models.CompanyMember, models.CompanyMember.user_id == models.User.id)
        .join(models.Company, models.Company.id == models.CompanyMember.company_id)
        .filter(models.Company.name == script.COMPANY_NAME)
        .all()
    )
    assert len(users) == 4

    printed_passwords: list[str] = []
    for user in users:
        matching_lines = [line for line in first_out.splitlines() if user.email in line]
        assert len(matching_lines) == 1, f"el correo debe aparecer una vez: {user.email}"
        tokens = matching_lines[0].split()
        verified = [t for t in tokens if auth.verify_password(t, user.hashed_password)]
        assert len(verified) == 1, "la linea debe contener la contrasena que verifica contra el hash"
        assert first_out.count(verified[0]) == 1
        printed_passwords.append(verified[0])

    assert len(set(printed_passwords)) == 4

    assert script.main([]) == 0
    second_out = capsys.readouterr().out
    for password in printed_passwords:
        assert password not in second_out


# Correccion: DEPLOY_ENV en produccion bloquea sin escribir (variantes con espacios y mayusculas).
@pytest.mark.parametrize("deploy_env", ["prod", "production", " PROD ", "Production "])
def test_refuses_deploy_env_production_without_writing(db, script, monkeypatch, deploy_env):
    before = _snapshot_db(db, script)
    monkeypatch.setenv("DEPLOY_ENV", deploy_env)

    with pytest.raises(RuntimeError):
        script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    assert _snapshot_db(db, script) == before


# Correccion: un correo de la plantilla ya ocupado por un usuario ajeno falla antes de escribir (tambien dry_run).
@pytest.mark.parametrize("dry_run", [False, True])
def test_preexisting_user_with_template_email_fails_without_writing(db, script, dry_run):
    make_user(db, email="gestor.gestionada@example.com")
    before = _snapshot_db(db, script)

    with pytest.raises(ValueError, match="gestor.gestionada@example.com"):
        script.run(db, dry_run=dry_run, reference_date=REFERENCE_DATE)
    assert _snapshot_db(db, script) == before


# Correccion: membresia de monitor inactiva se omite con [WARNING] y no falla en otro mes.
def test_inactive_monitor_membership_is_skipped_with_warning(db, script, capsys):
    script.run(db, dry_run=False, reference_date=REFERENCE_DATE)
    company = _managed_company(db, script)
    monitor = db.query(models.User).filter(models.User.email == "monitor.uno.gestionada@example.com").one()
    member = (
        db.query(models.CompanyMember)
        .filter(models.CompanyMember.user_id == monitor.id, models.CompanyMember.company_id == company.id)
        .one()
    )
    member.is_active = False
    db.commit()

    summary = script.run(db, dry_run=False, reference_date=date(2026, 4, 10))
    script.print_summary(summary)

    assert "[WARNING]" in capsys.readouterr().out
    assert summary.warnings
    april_logs = db.query(models.WorkLog).filter(models.WorkLog.user_id == monitor.id).all()
    assert april_logs
    assert {(wl.start_date.year, wl.start_date.month) for wl in april_logs} == {(2026, 3)}
