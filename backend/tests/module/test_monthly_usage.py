"""Pico mensual de miembros activos por empresa (#280, R-MOD-23, R-MOD-24).

Repositorio `SqlAlchemyCompanyMonthlyUsageRepository` sobre la BD SQLite del fixture `db`, y casos de uso de
membresia (alta, activacion, aceptacion, cambio de rol, invitacion) con `usage_repo` inyectado. Las empresas
de estas pruebas no tienen plan (sin limites) para aislar el pico de la evaluacion de limites.

Reglas: el pico solo sube (max de lo guardado y del recuento proyectado), se guarda por empresa y por mes
(dia 1), la invitacion pendiente no ocupa plaza ni sube el pico, y la escritura del pico va en la misma
transaccion que el miembro (sin commit en el repositorio).
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import models
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.application.use_cases.accept_invitation import AcceptInvitationUseCase
from src.membership.application.use_cases.add_member import AddMemberUseCase
from src.membership.application.use_cases.create_invitation import CreateInvitationUseCase
from src.membership.application.use_cases.set_member_role import SetMemberRoleUseCase
from src.membership.application.use_cases.set_member_status import SetMemberStatusUseCase
from src.membership.infrastructure.company_invitation_repository import SqlAlchemyCompanyInvitationRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.module.infrastructure.company_monthly_usage_repository import SqlAlchemyCompanyMonthlyUsageRepository

from tests.factories import make_company, make_member, make_user


def _current_month() -> date:
    """Mes natural en Europe/Madrid, el dia 1 (criterio de R-MOD-23)."""
    return datetime.now(ZoneInfo("Europe/Madrid")).date().replace(day=1)


def _peak(db, company, month: date | None = None):
    """Fila del pico guardada para la empresa y el mes (None si no existe)."""
    db.expire_all()
    return (
        db.query(models.CompanyMonthlyUsage).filter_by(company_id=company.id, month=month or _current_month()).first()
    )


def _peak_values(db, company) -> tuple[int, int] | None:
    row = _peak(db, company)
    return None if row is None else (row.peak_monitors, row.peak_managers)


def _repo_uc(db):
    return SqlAlchemyCompanyMemberRepository(db), SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db)


def _add_uc(db) -> AddMemberUseCase:
    return AddMemberUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyAuditLog(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _status_uc(db) -> SetMemberStatusUseCase:
    member_repo, user_repo, audit = _repo_uc(db)
    return SetMemberStatusUseCase(
        member_repo,
        user_repo,
        audit,
        SqlAlchemyCompanyRepository(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _role_uc(db) -> SetMemberRoleUseCase:
    member_repo, user_repo, audit = _repo_uc(db)
    return SetMemberRoleUseCase(
        member_repo,
        user_repo,
        audit,
        SqlAlchemyCompanyRepository(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _invitation_uc(db, captured: list[dict]) -> CreateInvitationUseCase:
    async def _send(*, email, company_name, inviter_name, token):
        captured.append({"email": str(email), "token": token})

    return CreateInvitationUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyCompanyInvitationRepository(db),
        SqlAlchemyAuditLog(db),
        email_sender=_send,
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _accept_uc(db) -> AcceptInvitationUseCase:
    return AcceptInvitationUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyCompanyInvitationRepository(db),
        SqlAlchemyAuditLog(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


# --- Repositorio SqlAlchemyCompanyMonthlyUsageRepository (R-MOD-23) ---


async def test_raise_peak_inserta_la_fila_si_no_existe(db):
    """#280 (R-MOD-23): el primer raise_peak de la empresa y el mes crea la fila con esos picos."""
    company = make_company(db)
    repo = SqlAlchemyCompanyMonthlyUsageRepository(db)

    assert await repo.get(str(company.id), _current_month()) is None

    await repo.raise_peak(str(company.id), _current_month(), monitors=3, managers=1)

    usage = await repo.get(str(company.id), _current_month())
    assert usage is not None
    assert (usage.peak_monitors, usage.peak_managers) == (3, 1)


async def test_raise_peak_nunca_baja_el_pico(db):
    """#280 (R-MOD-23): cada pico queda en max(guardado, nuevo); un recuento menor no lo reduce."""
    company = make_company(db)
    repo = SqlAlchemyCompanyMonthlyUsageRepository(db)
    month = _current_month()

    await repo.raise_peak(str(company.id), month, monitors=5, managers=2)
    await repo.raise_peak(str(company.id), month, monitors=2, managers=1)
    usage = await repo.get(str(company.id), month)
    assert (usage.peak_monitors, usage.peak_managers) == (5, 2)

    await repo.raise_peak(str(company.id), month, monitors=6, managers=0)
    usage = await repo.get(str(company.id), month)
    assert (usage.peak_monitors, usage.peak_managers) == (6, 2)


async def test_raise_peak_no_confirma_la_transaccion(db):
    """#280 (R-MOD-23, R-AUD-01): raise_peak hace flush, no commit; se confirma con el miembro en la misma transaccion."""
    company = make_company(db)
    repo = SqlAlchemyCompanyMonthlyUsageRepository(db)

    await repo.raise_peak(str(company.id), _current_month(), monitors=4, managers=1)
    db.rollback()

    assert await repo.get(str(company.id), _current_month()) is None


async def test_cambio_de_mes_crea_fila_nueva(db):
    """#280 (R-MOD-23): cada mes tiene su propia fila; el pico de un mes no cambia al escribir otro."""
    company = make_company(db)
    repo = SqlAlchemyCompanyMonthlyUsageRepository(db)
    may, june = date(2027, 5, 1), date(2027, 6, 1)

    await repo.raise_peak(str(company.id), may, monitors=7, managers=2)
    await repo.raise_peak(str(company.id), june, monitors=1, managers=1)

    may_usage = await repo.get(str(company.id), may)
    june_usage = await repo.get(str(company.id), june)
    assert (may_usage.peak_monitors, may_usage.peak_managers) == (7, 2)
    assert (june_usage.peak_monitors, june_usage.peak_managers) == (1, 1)


async def test_picos_de_una_empresa_no_afectan_a_otra(db):
    """#280 (R-MOD-23, aislamiento multiempresa): el repositorio filtra siempre por company_id."""
    company_a = make_company(db)
    company_b = make_company(db)
    repo = SqlAlchemyCompanyMonthlyUsageRepository(db)

    await repo.raise_peak(str(company_a.id), _current_month(), monitors=9, managers=3)

    assert await repo.get(str(company_b.id), _current_month()) is None
    assert await repo.get(str(company_a.id), _current_month()) is not None


# --- Casos de uso con usage_repo inyectado (R-MOD-23, R-MOD-24) ---


async def test_alta_de_monitor_sube_el_pico_al_recuento_activo(db):
    """#280 (R-MOD-23): el alta de un worker sube el pico de monitores al recuento activo tras la operacion."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    new_worker = make_user(db, email="nuevo.monitor@sierra.es")
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")

    await _add_uc(db).execute(actor_id=str(pa.id), company_id=str(company.id), email=new_worker.email)

    assert _peak_values(db, company) == (2, 1)


async def test_activacion_sube_el_pico(db):
    """#280 (R-MOD-23): activar un miembro inactivo sube el pico si el recuento activo lo supera."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    inactive_worker = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    make_member(db, inactive_worker, company, role="worker", is_active=False)

    await _status_uc(db).execute(
        actor_id=str(pa.id),
        company_id=str(company.id),
        user_id=str(inactive_worker.id),
        is_active=True,
    )

    assert _peak_values(db, company) == (2, 1)


async def test_aceptacion_de_invitacion_sube_el_pico(db):
    """#280 (R-MOD-23): aceptar una invitacion ocupa plaza y sube el pico con los recuentos proyectados."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    invitee = make_user(db, email="candidato.pico@sierra.es")
    captured: list[dict] = []
    await _invitation_uc(db, captured).execute(
        actor_id=str(manager.id), company_id=str(company.id), email=invitee.email
    )

    await _accept_uc(db).execute(user_id=str(invitee.id), token=captured[0]["token"])

    assert _peak_values(db, company) == (2, 1)


async def test_cambio_de_rol_sube_el_pico_de_responsables(db):
    """#280 (R-MOD-23): promover a un worker a manager sube el pico de responsables con el recuento proyectado."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")

    await _role_uc(db).execute(actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker.id), role="manager")

    assert _peak_values(db, company) == (0, 2)


async def test_cambio_de_rol_nunca_baja_el_pico_de_monitores(db):
    """#280 (R-MOD-23): el pico de monitores guardado no baja cuando un worker pasa a manager."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    new_worker = make_user(db, email="monitor.extra@sierra.es")
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    await _add_uc(db).execute(actor_id=str(pa.id), company_id=str(company.id), email=new_worker.email)
    assert _peak_values(db, company) == (2, 1)

    await _role_uc(db).execute(actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker.id), role="manager")

    assert _peak_values(db, company) == (2, 2)


async def test_desactivar_no_baja_el_pico_ni_se_comprueba(db):
    """#280 (R-MOD-23, R-MOD-24): desactivar no toca el pico guardado."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    inactive_worker = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    make_member(db, inactive_worker, company, role="worker", is_active=False)
    # Activar: 2 monitores activos (worker e inactive_worker) -> pico (2, 1)
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(inactive_worker.id), is_active=True
    )
    assert _peak_values(db, company) == (2, 1)

    # Desactivar: vuelve a 1 monitor activo, el pico guardado no baja
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(inactive_worker.id), is_active=False
    )

    assert _peak_values(db, company) == (2, 1)


async def test_desactivar_a_uno_y_activar_a_otro_no_sube_el_pico(db):
    """#280 (R-MOD-23): la baja de un monitor seguida del alta de otro deja el recuento igual y el pico no sube."""
    company = make_company(db)
    manager = make_user(db)
    worker_a = make_user(db)
    worker_b = make_user(db)
    worker_c = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker_a, company, role="worker")
    make_member(db, worker_b, company, role="worker", is_active=False)
    make_member(db, worker_c, company, role="worker", is_active=False)

    # Activar B: 2 monitores activos (A y B) -> pico 2
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker_b.id), is_active=True
    )
    assert _peak_values(db, company) == (2, 1)

    # Desactivar A y activar C: siguen siendo 2 monitores activos (B y C)
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker_a.id), is_active=False
    )
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker_c.id), is_active=True
    )

    assert _peak_values(db, company) == (2, 1)


async def test_activar_antes_de_desactivar_sube_el_pico(db):
    """#280 (R-MOD-23): si se activa antes de desactivar, el pico registra el maximo transitorio (3)."""
    company = make_company(db)
    manager = make_user(db)
    worker_a = make_user(db)
    worker_b = make_user(db)
    worker_c = make_user(db)
    pa = make_user(db, role="admin")
    make_member(db, manager, company, role="manager")
    make_member(db, worker_a, company, role="worker")
    make_member(db, worker_b, company, role="worker")
    make_member(db, worker_c, company, role="worker", is_active=False)

    # Activar C: 3 monitores activos -> pico 3
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker_c.id), is_active=True
    )
    assert _peak_values(db, company) == (3, 1)

    # Desactivar A: vuelven a ser 2, pero el pico no baja
    await _status_uc(db).execute(
        actor_id=str(pa.id), company_id=str(company.id), user_id=str(worker_a.id), is_active=False
    )

    assert _peak_values(db, company) == (3, 1)


async def test_invitacion_pendiente_no_suma_al_pico(db):
    """#280 (R-MOD-23): crear una invitacion pendiente no sube el pico; solo lo hace la aceptacion."""
    company = make_company(db)
    manager = make_user(db)
    worker = make_user(db)
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company, role="worker")
    invitee = make_user(db, email="pendiente.pico@sierra.es")
    captured: list[dict] = []

    await _invitation_uc(db, captured).execute(
        actor_id=str(manager.id), company_id=str(company.id), email=invitee.email
    )

    assert len(captured) == 1
    assert _peak(db, company) is None or _peak(db, company).peak_monitors == 0


async def test_alta_en_una_empresa_no_sube_el_pico_de_otra(db):
    """#280 (R-MOD-23, aislamiento multiempresa): el pico se escribe solo en la empresa que cambia."""
    company_a = make_company(db)
    company_b = make_company(db)
    manager_b = make_user(db)
    worker_b = make_user(db)
    make_member(db, manager_b, company_b, role="manager")
    make_member(db, worker_b, company_b, role="worker")
    manager_a = make_user(db)
    make_member(db, manager_a, company_a, role="manager")
    new_worker = make_user(db, email="solo.empresa.a@sierra.es")
    pa = make_user(db, role="admin")

    await _add_uc(db).execute(actor_id=str(pa.id), company_id=str(company_a.id), email=new_worker.email)

    assert _peak_values(db, company_a) == (1, 1)
    assert _peak(db, company_b) is None
