"""Liberacion de bloqueos al salir de los casos de uso (#590).

Los casos de uso leen con `for_update=True` antes de decidir. Si la salida (excepcion o retorno anticipado)
no confirma ni revierte, la transaccion y sus bloqueos quedan abiertos hasta cerrar la sesion. En SQLite
`FOR UPDATE` no tiene efecto, asi que el criterio observable es `db.in_transaction() is False` a la salida.

Los datos se confirman antes de actuar: las fabricas hacen refresh tras su commit y eso reabre la transaccion,
por eso `_settle` confirma de nuevo y los ids se capturan como cadenas antes de ese punto.
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import models
import pytest
from src.access.application.use_cases.user.set_user_status import SetUserStatusUseCase
from src.access.application.use_cases.user.update_user import UpdateUserUseCase
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.application.use_cases.create_own_company import CreateOwnCompanyUseCase
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.application.use_cases.accept_invitation import AcceptInvitationUseCase
from src.membership.application.use_cases.remove_member import REASON_HAS_WORK_LOGS, RemoveMemberUseCase
from src.membership.domain.entities.company_invitation import generate_invitation_token
from src.membership.infrastructure.company_invitation_repository import SqlAlchemyCompanyInvitationRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.module.infrastructure.company_monthly_usage_repository import SqlAlchemyCompanyMonthlyUsageRepository
from src.shared.domain.domain_exceptions import (
    ConflictException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)

from tests.factories import make_company, make_member, make_user, make_work_log


def _settle(db) -> None:
    """Confirma la preparacion y deja la sesion sin transaccion: el caso de uso debe abrirla."""
    db.commit()
    assert db.in_transaction() is False


def _assert_released(db) -> None:
    assert db.in_transaction() is False, (
        "la sesion conserva la transaccion abierta a la salida: no se libera el bloqueo"
    )


def _make_invitation(db, *, company_id: str, email: str, invited_by_id: str) -> str:
    """Persiste una invitacion pendiente y devuelve el token en claro (solo existe en el test)."""
    raw_token, token_hash = generate_invitation_token()
    db.add(
        models.CompanyInvitation(
            company_id=company_id,
            email=email,
            token_hash=token_hash,
            invited_by_user_id=invited_by_id,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
    )
    db.commit()
    return raw_token


def _accept_use_case(db) -> AcceptInvitationUseCase:
    return AcceptInvitationUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyCompanyInvitationRepository(db),
        SqlAlchemyAuditLog(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _create_own_use_case(db) -> CreateOwnCompanyUseCase:
    return CreateOwnCompanyUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyAuditLog(db),
    )


def _remove_member_use_case(db) -> RemoveMemberUseCase:
    return RemoveMemberUseCase(SqlAlchemyCompanyMemberRepository(db), SqlAlchemyAuditLog(db))


def _update_user_use_case(db) -> UpdateUserUseCase:
    return UpdateUserUseCase(SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db))


def _set_user_status_use_case(db) -> SetUserStatusUseCase:
    return SetUserStatusUseCase(SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db))


# --- CreateOwnCompanyUseCase.execute (#495, #590) ---------------------------------------------------------------


async def test_create_own_company_usuario_inexistente_libera_transaccion(db):
    # #495: usuario inexistente -> EntityNotFoundException tras el SELECT con FOR UPDATE
    user_id = str(uuid.uuid4())
    _settle(db)

    with pytest.raises(EntityNotFoundException):
        await _create_own_use_case(db).execute(user_id=user_id, name="Trabajo de prueba")

    _assert_released(db)


async def test_create_own_company_maximo_de_trabajos_propios_libera_transaccion(db):
    # #495: maximo de 5 trabajos propios activos alcanzado -> ConflictException
    user = make_user(db)
    for _ in range(5):
        company = make_company(db)
        make_member(db, user, company, role="worker", is_active=True)
    user_id = str(user.id)
    _settle(db)

    with pytest.raises(ConflictException):
        await _create_own_use_case(db).execute(user_id=user_id, name="Sexto trabajo de prueba")

    _assert_released(db)


# --- AcceptInvitationUseCase.execute (R-MEM-07, R-MEM-23 a R-MEM-25, #590) -------------------------------------


async def test_accept_invitation_token_invalido_libera_transaccion(db):
    # R-MEM-07: token que no corresponde a ninguna invitacion -> EntityNotFoundException
    user = make_user(db)
    user_id = str(user.id)
    unknown_token = secrets.token_urlsafe(32)
    _settle(db)

    with pytest.raises(EntityNotFoundException):
        await _accept_use_case(db).execute(user_id=user_id, token=unknown_token)

    _assert_released(db)


async def test_accept_invitation_correo_distinto_libera_transaccion(db):
    # R-MEM-07: el correo de la sesion no coincide con el de la invitacion -> UnauthorizedDomainActionException
    inviter = make_user(db, role="admin")
    company = make_company(db)
    user = make_user(db)
    invited_email = f"otro_{uuid.uuid4().hex[:8]}@test.com"
    token = _make_invitation(db, company_id=str(company.id), email=invited_email, invited_by_id=str(inviter.id))
    user_id = str(user.id)
    _settle(db)

    with pytest.raises(UnauthorizedDomainActionException):
        await _accept_use_case(db).execute(user_id=user_id, token=token)

    _assert_released(db)


async def test_accept_invitation_usuario_plataforma_libera_transaccion(db):
    # R-MEM-07: un administrador de plataforma no puede ser miembro -> ValidationDomainException
    pa = make_user(db, role="admin")
    company = make_company(db)
    token = _make_invitation(db, company_id=str(company.id), email=pa.email, invited_by_id=str(pa.id))
    pa_id = str(pa.id)
    _settle(db)

    with pytest.raises(ValidationDomainException):
        await _accept_use_case(db).execute(user_id=pa_id, token=token)

    _assert_released(db)


async def test_accept_invitation_empresa_inactiva_libera_transaccion(db):
    # R-MEM-07: la empresa de la invitacion esta inactiva -> UnauthorizedDomainActionException
    inviter = make_user(db, role="admin")
    company = make_company(db, is_active=False)
    user = make_user(db)
    token = _make_invitation(db, company_id=str(company.id), email=user.email, invited_by_id=str(inviter.id))
    user_id = str(user.id)
    _settle(db)

    with pytest.raises(UnauthorizedDomainActionException):
        await _accept_use_case(db).execute(user_id=user_id, token=token)

    _assert_released(db)


async def test_accept_invitation_exito_sin_cambios_libera_transaccion(db):
    # R-MEM-23 a R-MEM-25: el usuario ya es miembro activo -> changed=False, la invitacion se confirma con commit
    inviter = make_user(db, role="admin")
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, role="worker", is_active=True)
    token = _make_invitation(db, company_id=str(company.id), email=user.email, invited_by_id=str(inviter.id))
    user_id = str(user.id)
    _settle(db)

    result = await _accept_use_case(db).execute(user_id=user_id, token=token)

    assert result.changed is False
    _assert_released(db)


async def test_accept_invitation_exito_con_alta_libera_transaccion(db):
    # R-MEM-23 a R-MEM-25: alta de un miembro nuevo -> changed=True, la membresia se confirma con commit
    inviter = make_user(db, role="admin")
    company = make_company(db)
    user = make_user(db)
    token = _make_invitation(db, company_id=str(company.id), email=user.email, invited_by_id=str(inviter.id))
    user_id = str(user.id)
    _settle(db)

    result = await _accept_use_case(db).execute(user_id=user_id, token=token)

    assert result.changed is True
    _assert_released(db)


# --- RemoveMemberUseCase.execute (R-MEM-10, #590) ---------------------------------------------------------------


async def test_remove_member_miembro_inexistente_libera_transaccion(db):
    # R-MEM-10: no hay membresia entre el usuario y la empresa -> EntityNotFoundException
    company = make_company(db)
    actor = make_user(db, role="admin")
    user = make_user(db)
    company_id, actor_id, user_id = str(company.id), str(actor.id), str(user.id)
    _settle(db)

    with pytest.raises(EntityNotFoundException):
        await _remove_member_use_case(db).execute(
            actor_id=actor_id, company_id=company_id, user_id=user_id, actor_is_platform_admin=True
        )

    _assert_released(db)


async def test_remove_member_manager_sin_permiso_libera_transaccion(db):
    # R-MEM-10: un manager no puede borrar a otro manager (solo el PA) -> UnauthorizedDomainActionException
    company = make_company(db)
    actor = make_user(db)
    target = make_user(db)
    make_member(db, target, company, role="manager", is_active=True)
    company_id, actor_id, target_id = str(company.id), str(actor.id), str(target.id)
    _settle(db)

    with pytest.raises(UnauthorizedDomainActionException):
        await _remove_member_use_case(db).execute(
            actor_id=actor_id, company_id=company_id, user_id=target_id, actor_is_platform_admin=False
        )

    _assert_released(db)


async def test_remove_member_ya_inactivo_con_turnos_libera_transaccion(db):
    # R-MEM-10: membresia ya inactiva con turnos -> retorna sin escribir, pero el SELECT abrio la transaccion
    company = make_company(db)
    actor = make_user(db, role="admin")
    worker = make_user(db)
    make_member(db, worker, company, role="worker", is_active=False)
    make_work_log(db, worker, company)
    company_id, actor_id, worker_id = str(company.id), str(actor.id), str(worker.id)
    _settle(db)

    result = await _remove_member_use_case(db).execute(
        actor_id=actor_id, company_id=company_id, user_id=worker_id, actor_is_platform_admin=True
    )

    assert result.deleted is False
    assert result.deactivated is True
    assert result.reason == REASON_HAS_WORK_LOGS
    _assert_released(db)


# --- UpdateUserUseCase.execute (R-ACC-30 a R-ACC-32, #590) ------------------------------------------------------


async def test_update_user_email_duplicado_libera_transaccion(db):
    # ConflictException: el correo nuevo ya esta registrado por otro usuario
    actor = make_user(db, role="admin")
    target = make_user(db)
    other = make_user(db)
    actor_id, target_id, other_email = str(actor.id), str(target.id), other.email
    _settle(db)

    with pytest.raises(ConflictException):
        await _update_user_use_case(db).execute(actor_id=actor_id, user_id=target_id, changes={"email": other_email})

    _assert_released(db)


async def test_update_user_autodesactivacion_libera_transaccion(db):
    # R-ACC-30 a R-ACC-32: el PA no puede desactivarse a si mismo -> UnauthorizedDomainActionException
    pa = make_user(db, role="admin")
    pa_id = str(pa.id)
    _settle(db)

    with pytest.raises(UnauthorizedDomainActionException):
        await _update_user_use_case(db).execute(actor_id=pa_id, user_id=pa_id, changes={"is_active": False})

    _assert_released(db)


# --- SetUserStatusUseCase.execute (R-ACC-30 a R-ACC-32, #590) ---------------------------------------------------


async def test_set_user_status_autodesactivacion_libera_transaccion(db):
    # R-ACC-30 a R-ACC-32: el PA no puede desactivarse a si mismo -> UnauthorizedDomainActionException
    pa = make_user(db, role="admin")
    pa_id = str(pa.id)
    _settle(db)

    with pytest.raises(UnauthorizedDomainActionException):
        await _set_user_status_use_case(db).execute(actor_id=pa_id, user_id=pa_id, is_active=False)

    _assert_released(db)


async def test_set_user_status_ultimo_pa_activo_libera_transaccion(db):
    # R-ACC-30 a R-ACC-32: la plataforma no puede quedarse sin PA activos -> ConflictException
    # El actor es otro PA inactivo, asi que el objetivo es el unico PA activo.
    target = make_user(db, role="admin", is_active=True)
    actor = make_user(db, role="admin", is_active=False)
    target_id, actor_id = str(target.id), str(actor.id)
    _settle(db)

    with pytest.raises(ConflictException):
        await _set_user_status_use_case(db).execute(actor_id=actor_id, user_id=target_id, is_active=False)

    _assert_released(db)
