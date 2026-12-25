"""Script idempotente de datos de prueba para la empresa Demo (issue #334).

Crea 12 monitores (membresias worker) con tarifas y tipos de turno en las tres unidades
(hours, days, fixed) y turnos repartidos en el mes anterior y el actual, incluyendo
solapes y al menos un turno que cruza medianoche. Calcula importes con CreateWorkLogUseCase.

Uso (desde backend/):
    python3 -m scripts.seed_demo_data [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import auth
import database
import models
from contracts import RatesConfig, WorklogDefinitions, validate_allowed_email_domain
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

DEMO_COMPANY_NAME = "Demo"
FORBIDDEN_ENVIRONMENTS = frozenset({"production", "prod"})

DEMO_WORKLOG_DEFINITIONS: dict[str, dict[str, Any]] = {
    "particular": {"unit": "hours", "label": "Clase Particular", "options": [], "is_active": True},
    "colectiva": {"unit": "hours", "label": "Clase Colectiva", "options": [], "is_active": True},
    "jornada": {"unit": "days", "label": "Jornada Completa", "options": [{"name": "dieta", "per_unit": False}], "is_active": True},
    "guardia": {"unit": "fixed", "label": "Guardia de Pista", "options": [], "is_active": True},
}


@dataclass(frozen=True)
class DemoMonitorSpec:
    email: str
    first_name: str
    last_name: str
    is_gross: bool


@dataclass(frozen=True)
class DemoShiftSpec:
    monitor_index: int
    work_type: str
    start_date: date
    end_date: date
    start_time: time | None
    end_time: time | None
    description: str
    extra_data: dict[str, Any]
    is_overlap: bool = False
    crosses_midnight: bool = False


@dataclass
class DemoSeedSummary:
    dry_run: bool
    worklog_definitions_added: int = 0
    users_created: int = 0
    memberships_created: int = 0
    rates_updated: int = 0
    work_logs_created: int = 0
    overlaps_created: int = 0
    midnight_work_logs_created: int = 0


DEMO_MONITORS: tuple[DemoMonitorSpec, ...] = (
    DemoMonitorSpec("elena.martin.demo@example.com", "Elena", "Martin", True),
    DemoMonitorSpec("carlos.ruiz.demo@example.com", "Carlos", "Ruiz", False),
    DemoMonitorSpec("lucia.fernandez.demo@example.com", "Lucia", "Fernandez", True),
    DemoMonitorSpec("javier.lopez.demo@example.com", "Javier", "Lopez", False),
    DemoMonitorSpec("sofia.gomez.demo@example.com", "Sofia", "Gomez", True),
    DemoMonitorSpec("miguel.sanchez.demo@example.com", "Miguel", "Sanchez", False),
    DemoMonitorSpec("paula.diaz.demo@example.com", "Paula", "Diaz", True),
    DemoMonitorSpec("david.moreno.demo@example.com", "David", "Moreno", False),
    DemoMonitorSpec("alba.alvarez.demo@example.com", "Alba", "Alvarez", True),
    DemoMonitorSpec("pablo.romero.demo@example.com", "Pablo", "Romero", False),
    DemoMonitorSpec("marta.navarro.demo@example.com", "Marta", "Navarro", True),
    DemoMonitorSpec("diego.torres.demo@example.com", "Diego", "Torres", False),
)


class _BatchDashboardCache(DashboardCachePort):
    """Doble sin red durante el lote; la cache se invalida una vez al finalizar."""

    def invalidate_company(self, company_id: str) -> None:
        return None


def assert_not_production(env: str | None = None) -> None:
    """Impide ejecutar el script en entornos de produccion."""
    raw = os.getenv("ENVIRONMENT", "") if env is None else env
    normalized = raw.strip().lower()
    if normalized in FORBIDDEN_ENVIRONMENTS:
        raise RuntimeError(f"Ejecucion bloqueada: ENVIRONMENT='{raw.strip()}' no admite datos de prueba demo.")


def _build_rates_config(index: int) -> dict[str, dict[str, Any]]:
    raw_rates = {
        "particular": {"base_rate": float(22 + (index % 5) * 2), "tax_overrides": {}, "extras": {}},
        "colectiva": {"base_rate": float(28 + (index % 4) * 3), "tax_overrides": {}, "extras": {}},
        "jornada": {
            "base_rate": float(140 + (index % 3) * 15),
            "tax_overrides": {},
            "extras": {"dieta": {"value": 15.0}},
        },
        "guardia": {"base_rate": float(55 + (index % 4) * 5), "tax_overrides": {}, "extras": {}},
    }
    RatesConfig.model_validate(raw_rates)
    return raw_rates


def _month_starts(reference_date: date) -> tuple[date, date]:
    current_first = reference_date.replace(day=1)
    prev_first = (current_first - timedelta(days=1)).replace(day=1)
    return prev_first, current_first


def _plan_shifts(reference_date: date) -> list[DemoShiftSpec]:
    """Planifica turnos deterministas en 2 meses (anterior y actual) con 3 unidades, solapes y medianoche."""
    shifts: list[DemoShiftSpec] = []
    hourly_slots = (
        ("particular", time(9, 0), time(11, 0), "Clase particular de manana"),
        ("colectiva", time(10, 0), time(13, 0), "Grupo debutantes"),
        ("particular", time(14, 0), time(16, 30), "Clase particular de tarde"),
        ("colectiva", time(9, 30), time(12, 30), "Cursillo intermedio"),
    )

    for month_first in _month_starts(reference_date):
        for idx in range(len(DEMO_MONITORS)):
            base_day = 2 + (idx % 10)
            for slot_idx, (work_type, st, et, desc) in enumerate(hourly_slots):
                day_num = base_day + slot_idx * 4
                shift_day = month_first.replace(day=day_num)
                shifts.append(
                    DemoShiftSpec(
                        monitor_index=idx,
                        work_type=work_type,
                        start_date=shift_day,
                        end_date=shift_day,
                        start_time=st,
                        end_time=et,
                        description=desc,
                        extra_data={},
                    )
                )

            if idx % 2 == 0:
                j_start = month_first.replace(day=18 + (idx % 6))
                has_dieta = (idx // 2) % 2 == 0
                shifts.append(
                    DemoShiftSpec(
                        monitor_index=idx,
                        work_type="jornada",
                        start_date=j_start,
                        end_date=j_start + timedelta(days=1),
                        start_time=None,
                        end_time=None,
                        description="Jornada completa de fin de semana",
                        extra_data={"opciones": {"dieta": True}} if has_dieta else {},
                    )
                )

            if idx % 3 == 0:
                g_day = month_first.replace(day=21 + (idx % 5))
                shifts.append(
                    DemoShiftSpec(
                        monitor_index=idx,
                        work_type="guardia",
                        start_date=g_day,
                        end_date=g_day,
                        start_time=time(8, 30),
                        end_time=time(10, 0),
                        description="Guardia de apertura de pistas",
                        extra_data={},
                    )
                )

        day_2 = month_first.replace(day=2)
        day_3 = month_first.replace(day=3)
        day_14 = month_first.replace(day=14)
        shifts.append(
            DemoShiftSpec(
                monitor_index=0,
                work_type="colectiva",
                start_date=day_2,
                end_date=day_2,
                start_time=time(10, 0),
                end_time=time(12, 0),
                description="Refuerzo colectivo solapado",
                extra_data={},
                is_overlap=True,
            )
        )
        shifts.append(
            DemoShiftSpec(
                monitor_index=1,
                work_type="particular",
                start_date=day_3,
                end_date=day_3,
                start_time=time(9, 30),
                end_time=time(11, 30),
                description="Clase particular solapada",
                extra_data={},
                is_overlap=True,
            )
        )
        shifts.append(
            DemoShiftSpec(
                monitor_index=2,
                work_type="particular",
                start_date=day_14,
                end_date=day_14,
                start_time=time(22, 0),
                end_time=time(2, 0),
                description="Esqui nocturno y cierre de pista",
                extra_data={},
                crosses_midnight=True,
            )
        )

    return shifts


def _ensure_worklog_definitions(company: models.Company, *, dry_run: bool) -> int:
    current = dict(company.worklog_definitions or {})
    added = 0
    for key, definition in DEMO_WORKLOG_DEFINITIONS.items():
        if key not in current:
            current[key] = dict(definition)
            added += 1
    if added and not dry_run:
        WorklogDefinitions.model_validate(current)
        company.worklog_definitions = current
        flag_modified(company, "worklog_definitions")
    return added


def _ensure_monitors(
    db: Session,
    company: models.Company,
    *,
    dry_run: bool,
    summary: DemoSeedSummary,
) -> tuple[dict[int, Any], bool]:
    monitor_user_ids: dict[int, Any] = {}
    dirty = False

    for idx, spec in enumerate(DEMO_MONITORS):
        clean_email = validate_allowed_email_domain(spec.email.strip().lower())
        user = db.query(models.User).filter(func.lower(models.User.email) == clean_email).first()
        if user is None:
            summary.users_created += 1
            if not dry_run:
                user = models.User(
                    email=clean_email,
                    hashed_password=auth.get_password_hash(secrets.token_urlsafe(32)),
                    first_name=spec.first_name,
                    last_name=spec.last_name,
                    role=models.UserRole.user,
                    is_active=True,
                    is_2fa_enabled=False,
                    must_change_password=False,
                    email_verified_at=datetime.now(UTC),
                )
                db.add(user)
                db.flush()
                dirty = True

        desired_rates = _build_rates_config(idx)
        if user is None:
            summary.memberships_created += 1
            continue

        monitor_user_ids[idx] = user.id
        member = (
            db.query(models.CompanyMember)
            .filter(models.CompanyMember.user_id == user.id, models.CompanyMember.company_id == company.id)
            .first()
        )
        if member is None:
            summary.memberships_created += 1
            if not dry_run:
                db.add(
                    models.CompanyMember(
                        user_id=user.id,
                        company_id=company.id,
                        role=models.CompanyRole.worker,
                        is_active=True,
                        sort_order=10 + idx,
                        is_gross=spec.is_gross,
                        rates_config=desired_rates,
                    )
                )
                dirty = True
        else:
            existing_rates = dict(member.rates_config or {})
            missing = {k: v for k, v in desired_rates.items() if k not in existing_rates}
            if missing:
                summary.rates_updated += 1
                if not dry_run:
                    existing_rates.update(missing)
                    member.rates_config = existing_rates
                    flag_modified(member, "rates_config")
                    dirty = True

    return monitor_user_ids, dirty


async def _create_work_logs(db: Session, company_id: Any, items: list[tuple[Any, DemoShiftSpec]]) -> None:
    use_case = CreateWorkLogUseCase(
        work_log_repo=SqlAlchemyWorkLogRepository(db),
        company_repo=SqlAlchemyCompanyRepository(db),
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        user_repo=SqlAlchemyUserRepository(db),
        cache=_BatchDashboardCache(),
    )
    for user_id, shift in items:
        await use_case.execute(
            data={
                "user_id": user_id,
                "company_id": company_id,
                "type": shift.work_type,
                "start_date": shift.start_date,
                "end_date": shift.end_date,
                "start_time": shift.start_time,
                "end_time": shift.end_time,
                "extra_data": dict(shift.extra_data),
                "description": shift.description,
            }
        )


def run(db: Session, *, dry_run: bool = False, reference_date: date | None = None) -> DemoSeedSummary:
    """Rellena la empresa Demo con monitores, tarifas y turnos de forma idempotente."""
    assert_not_production()
    company = db.query(models.Company).filter(models.Company.name == DEMO_COMPANY_NAME).first()
    if company is None:
        raise LookupError("No existe la empresa 'Demo'. Ejecuta primero el sembrado inicial (seed.py).")

    summary = DemoSeedSummary(dry_run=dry_run)
    summary.worklog_definitions_added = _ensure_worklog_definitions(company, dry_run=dry_run)
    monitor_user_ids, members_dirty = _ensure_monitors(db, company, dry_run=dry_run, summary=summary)

    if not dry_run and (summary.worklog_definitions_added > 0 or members_dirty):
        db.commit()

    existing_keys = {
        (
            str(row.user_id),
            row.type,
            row.start_date,
            row.end_date,
            row.start_time,
            row.end_time,
            row.description,
        )
        for row in db.query(
            models.WorkLog.user_id,
            models.WorkLog.type,
            models.WorkLog.start_date,
            models.WorkLog.end_date,
            models.WorkLog.start_time,
            models.WorkLog.end_time,
            models.WorkLog.description,
        )
        .filter(models.WorkLog.company_id == company.id)
        .all()
    }

    pending: list[tuple[Any, DemoShiftSpec]] = []
    for shift in _plan_shifts(reference_date or date.today()):
        user_id = monitor_user_ids.get(shift.monitor_index)
        expected_end_date = shift.start_date + timedelta(days=1) if shift.crosses_midnight else shift.end_date
        dedup_key = (
            str(user_id) if user_id is not None else f"pending:{shift.monitor_index}",
            shift.work_type,
            shift.start_date,
            expected_end_date,
            shift.start_time,
            shift.end_time,
            shift.description,
        )
        if user_id is not None and dedup_key in existing_keys:
            continue

        summary.work_logs_created += 1
        if shift.is_overlap:
            summary.overlaps_created += 1
        if shift.crosses_midnight:
            summary.midnight_work_logs_created += 1
        existing_keys.add(dedup_key)
        if not dry_run and user_id is not None:
            pending.append((user_id, shift))

    if not dry_run and pending:
        asyncio.run(_create_work_logs(db, company.id, pending))
        RedisDashboardCache().invalidate_company(str(company.id))

    return summary


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 -m scripts.seed_demo_data",
        description="Siembra monitores y turnos de prueba idempotentes en la empresa Demo.",
    )
    parser.add_argument("--dry-run", action="store_true", help="cuenta lo que crearia sin escribir en la BD")
    return parser.parse_args(argv)


def print_summary(summary: DemoSeedSummary) -> None:
    mode = "--dry-run (simulacion, no se escribe nada)" if summary.dry_run else "aplicado"
    print(f"[INFO] Modo: {mode}")
    print(f"[INFO] Tipos de turno anadidos en Demo: {summary.worklog_definitions_added}")
    print(f"[INFO] Usuarios monitor creados: {summary.users_created}")
    print(f"[INFO] Membresias worker creadas: {summary.memberships_created}")
    print(f"[INFO] Tarifas actualizadas: {summary.rates_updated}")
    print(f"[INFO] Turnos creados: {summary.work_logs_created}")
    print(f"[INFO] Turnos solapados creados: {summary.overlaps_created}")
    print(f"[INFO] Turnos que cruzan medianoche: {summary.midnight_work_logs_created}")


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        assert_not_production()
        db = database.SessionLocal()
        try:
            summary = run(db, dry_run=args.dry_run)
        finally:
            db.close()
    except (RuntimeError, LookupError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[ERROR] Error al sembrar datos demo: {type(exc).__name__}", file=sys.stderr)
        return 1

    print_summary(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
