"""Empresa gestionada de prueba 'Escuela Gestionada de Prueba' (issue #494). Idempotente.

Crea un gestor y tres monitores, suscribe los modulos por defecto y genera turnos en las tres
unidades (hours, days, fixed) del mes de referencia. Las contrasenas de los usuarios nuevos se
generan en runtime y se imprimen una sola vez.

Uso (desde backend/): python3 -m scripts.seed_managed_company [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from typing import Any

import audit
import auth
import database
import models
from contracts import validate_allowed_email_domain
from sqlalchemy import func
from sqlalchemy.orm import Session
from src.module.infrastructure.default_module_subscriber import SqlAlchemyDefaultModuleSubscriber
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache

from scripts.create_personal_companies import DEFAULT_COMPANY_SETTINGS
from scripts.seed_demo_data import (
    DEMO_WORKLOG_DEFINITIONS,
    DemoShiftSpec,
    _build_rates_config,
    _create_work_logs,
    _ensure_worklog_definitions,
    assert_not_production,
)

COMPANY_NAME = "Escuela Gestionada de Prueba"
COMPANY_TAX_CONFIG = {"IRPF": 0.15}
SCRIPT_TAG = "seed_managed_company"

CredentialsCallback = Callable[[list[tuple[str, str]]], None]


@dataclass(frozen=True)
class PersonSpec:
    email: str
    first_name: str
    last_name: str
    role: models.CompanyRole
    monitor_index: int | None = None  # None = sin tarifas (gestor)


PEOPLE: tuple[PersonSpec, ...] = (
    PersonSpec("gestor.gestionada@example.com", "Gestor", "Gestionada", models.CompanyRole.manager),
    PersonSpec("monitor.uno.gestionada@example.com", "Monitor", "Uno", models.CompanyRole.worker, 0),
    PersonSpec("monitor.dos.gestionada@example.com", "Monitor", "Dos", models.CompanyRole.worker, 1),
    PersonSpec("monitor.tres.gestionada@example.com", "Monitor", "Tres", models.CompanyRole.worker, 2),
)


@dataclass
class ManagedSeedSummary:
    dry_run: bool
    companies_created: int = 0
    worklog_definitions_added: int = 0
    users_created: int = 0
    memberships_created: int = 0
    work_logs_created: int = 0
    warnings: list[str] = field(default_factory=list)


def _assert_deploy_env_allows_seed() -> None:
    """Bloquea la ejecucion si DEPLOY_ENV indica produccion (ademas de ENVIRONMENT)."""
    if os.getenv("DEPLOY_ENV", "").strip().lower() in {"prod", "production"}:
        raise RuntimeError("Ejecucion bloqueada: DEPLOY_ENV indica produccion.")


def _assert_emails_free(db: Session, company: models.Company | None) -> None:
    """Falla antes de escribir si una plantilla de correo pertenece a un usuario ajeno a la empresa."""
    for spec in PEOPLE:
        user = db.query(models.User).filter(func.lower(models.User.email) == spec.email).first()
        if user is None:
            continue
        member = None
        if company is not None:
            member = (
                db.query(models.CompanyMember)
                .filter(models.CompanyMember.user_id == user.id, models.CompanyMember.company_id == company.id)
                .first()
            )
        if member is None:
            raise ValueError(f"El correo {spec.email} ya pertenece a un usuario fuera de la empresa gestionada.")


def _find_company(db: Session) -> models.Company | None:
    """Empresa gestionada existente o None. Falla ante homonimas ambiguas o no gestionadas."""
    companies = db.query(models.Company).filter(models.Company.name == COMPANY_NAME).all()
    if len(companies) > 1:
        raise ValueError(f"Hay {len(companies)} empresas llamadas '{COMPANY_NAME}'. Resuelvelo manualmente.")
    if companies and not companies[0].is_managed:
        raise ValueError(f"La empresa '{COMPANY_NAME}' existe y no es gestionada. No se modifica.")
    return companies[0] if companies else None


def _planned_shifts(reference_date: date) -> list[DemoShiftSpec]:
    """Turnos deterministas de los dias 1..28 del mes de referencia para los tres monitores."""
    first = reference_date.replace(day=1)

    def shift(idx, kind, day, start, end, desc, extra=None):
        return DemoShiftSpec(idx, kind, first.replace(day=day), first.replace(day=day), start, end, desc, extra or {})

    shifts: list[DemoShiftSpec] = []
    for idx in range(3):
        for day in range(1 + idx, 29, 3):
            shifts.append(shift(idx, "particular", day, time(9, 0), time(11, 0), "Clase particular"))
            shifts.append(shift(idx, "colectiva", day, time(16, 0), time(18, 0), "Grupo colectivo"))
        for day in (6 + idx, 20 + idx):
            extra = {"opciones": {"dieta": True}} if (idx + day) % 2 == 0 else None
            shifts.append(shift(idx, "jornada", day, None, None, "Jornada completa", extra))
        shifts.append(shift(idx, "guardia", 25 + idx, time(8, 30), time(10, 0), "Guardia"))
    return shifts


def _new_user(spec: PersonSpec, email: str, password: str) -> models.User:
    return models.User(
        email=email,
        hashed_password=auth.get_password_hash(password),
        first_name=spec.first_name,
        last_name=spec.last_name,
        role=models.UserRole.user,
        is_active=True,
        is_2fa_enabled=False,
        must_change_password=False,
        email_verified_at=datetime.now(UTC),
    )


def _ensure_people(
    db: Session, company_id: Any | None, *, dry_run: bool, summary: ManagedSeedSummary
) -> tuple[dict[int, Any], list[tuple[str, str]], set[int]]:
    """Crea usuarios y membresias que falten, sin tocar los existentes.

    Devuelve los ids de usuario por indice de monitor, las credenciales de los usuarios nuevos y los
    indices de monitor omitidos (membresia inactiva o sin tarifas). Con company_id None (dry-run de
    empresa inexistente) no hay membresias que consultar.
    """
    monitor_user_ids: dict[int, Any] = {}
    credentials: list[tuple[str, str]] = []
    skipped: set[int] = set()

    for position, spec in enumerate(PEOPLE):
        email = validate_allowed_email_domain(spec.email.strip().lower())
        user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
        if user is None:
            summary.users_created += 1
            if not dry_run:
                password = secrets.token_urlsafe(32)
                user = _new_user(spec, email, password)
                db.add(user)
                db.flush()
                credentials.append((email, password))
        member = None
        if user is not None and company_id is not None:
            member = (
                db.query(models.CompanyMember)
                .filter(models.CompanyMember.user_id == user.id, models.CompanyMember.company_id == company_id)
                .first()
            )
        if member is not None and spec.monitor_index is not None and (not member.is_active or not member.rates_config):
            skipped.add(spec.monitor_index)
            summary.warnings.append(f"[WARNING] Monitor {spec.email} omitido: membresia inactiva o sin tarifas.")
        elif user is not None and spec.monitor_index is not None:
            monitor_user_ids[spec.monitor_index] = user.id
        if member is None:
            summary.memberships_created += 1
            if not dry_run:
                rates = _build_rates_config(spec.monitor_index) if spec.monitor_index is not None else {}
                db.add(
                    models.CompanyMember(
                        user_id=user.id,
                        company_id=company_id,
                        role=spec.role,
                        is_active=True,
                        sort_order=10 + position,
                        rates_config=rates,
                    )
                )
                audit.record_audit(
                    db,
                    action=audit.AuditAction.MEMBER_ADDED,
                    actor_id=None,
                    company_id=company_id,
                    target_user_id=user.id,
                    new_value={"is_active": True, "role": spec.role.value},
                    extra={"script": SCRIPT_TAG},
                )
    return monitor_user_ids, credentials, skipped


def _existing_keys(db: Session, company_id: Any) -> set[tuple]:
    """Claves de deduplicacion (user_id, type, start_date, end_date, start_time, end_time, description)."""
    cols = (models.WorkLog.user_id, models.WorkLog.type, models.WorkLog.start_date, models.WorkLog.end_date)
    cols += (models.WorkLog.start_time, models.WorkLog.end_time, models.WorkLog.description)
    rows = db.query(*cols).filter(models.WorkLog.company_id == company_id).all()
    return {(str(r[0]), *r[1:]) for r in rows}


def run(
    db: Session,
    *,
    dry_run: bool = False,
    reference_date: date | None = None,
    on_credentials: CredentialsCallback | None = None,
) -> ManagedSeedSummary:
    """Crea o completa de forma idempotente la empresa gestionada de prueba."""
    assert_not_production()
    _assert_deploy_env_allows_seed()
    summary = ManagedSeedSummary(dry_run=dry_run)

    company = _find_company(db)
    _assert_emails_free(db, company)
    if company is not None:
        summary.worklog_definitions_added = _ensure_worklog_definitions(company, dry_run=dry_run)
    else:
        summary.companies_created = 1
        summary.worklog_definitions_added = len(DEMO_WORKLOG_DEFINITIONS)
        if not dry_run:
            company = models.Company(
                id=uuid.uuid4(),
                name=COMPANY_NAME,
                tax_config=dict(COMPANY_TAX_CONFIG),
                worklog_definitions={k: dict(v) for k, v in DEMO_WORKLOG_DEFINITIONS.items()},
                settings=dict(DEFAULT_COMPANY_SETTINGS),
                is_active=True,
                is_managed=True,
            )
            db.add(company)
            audit.record_audit(
                db,
                action=audit.AuditAction.COMPANY_CREATED,
                actor_id=None,
                company_id=company.id,
                new_value={"name": COMPANY_NAME, "is_active": True, "is_managed": True},
                extra={"script": SCRIPT_TAG},
            )
            db.commit()
    company_id = company.id if company is not None else None
    if not dry_run:
        # Fuera del alta: si fallo en una ejecucion anterior, se reintenta (no duplica, R-MOD-11).
        asyncio.run(SqlAlchemyDefaultModuleSubscriber(db).subscribe_company(str(company_id)))

    monitor_user_ids, credentials, skipped = _ensure_people(db, company_id, dry_run=dry_run, summary=summary)
    if not dry_run:
        db.commit()
        if credentials and on_credentials is not None:
            on_credentials(credentials)

    existing = _existing_keys(db, company_id) if company_id is not None else set()
    pending: list[tuple[Any, DemoShiftSpec]] = []
    for shift in _planned_shifts(reference_date or date.today()):
        if shift.monitor_index in skipped:
            continue
        user_id = monitor_user_ids.get(shift.monitor_index)
        key = (str(user_id), shift.work_type, shift.start_date, shift.end_date, shift.start_time, shift.end_time)
        if user_id is not None and (*key, shift.description) in existing:
            continue
        summary.work_logs_created += 1
        if not dry_run and user_id is not None:
            pending.append((user_id, shift))

    if not dry_run and pending:
        try:
            asyncio.run(_create_work_logs(db, company_id, pending))
        finally:
            RedisDashboardCache().invalidate_company(str(company_id))
    return summary


def print_credentials(credentials: list[tuple[str, str]]) -> None:
    print("[WARNING] Credenciales de los usuarios nuevos. No se volveran a mostrar.")
    for email, password in credentials:
        print(f"[INFO] Credencial: {email} {password}")


def print_summary(summary: ManagedSeedSummary) -> None:
    mode = "--dry-run (simulacion, no se escribe nada)" if summary.dry_run else "aplicado"
    rows = (
        ("Modo", mode),
        ("Empresas gestionadas creadas", summary.companies_created),
        ("Tipos de turno anadidos", summary.worklog_definitions_added),
        ("Usuarios creados", summary.users_created),
        ("Membresias creadas", summary.memberships_created),
        ("Turnos creados", summary.work_logs_created),
    )
    for label, value in rows:
        print(f"[INFO] {label}: {value}")
    for warning in summary.warnings:
        print(warning)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m scripts.seed_managed_company")
    parser.add_argument("--dry-run", action="store_true", help="cuenta lo que crearia sin escribir en la BD")
    args = parser.parse_args(argv)
    try:
        assert_not_production()
        db = database.SessionLocal()
        try:
            summary = run(db, dry_run=args.dry_run, on_credentials=print_credentials)
        finally:
            db.close()
    except (RuntimeError, LookupError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[ERROR] Error al crear la empresa gestionada: {type(exc).__name__}", file=sys.stderr)
        return 1

    print_summary(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
