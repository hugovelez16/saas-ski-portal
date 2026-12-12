"""
Casos de uso de consulta de auditoria (#234): ListAuditLogsUseCase, ListAuditActionsUseCase y
PreviewAuditPurgeUseCase sobre el repositorio SQLAlchemy real (SQLite en memoria).

Fase roja: los modulos src.audit.application y src.audit.infrastructure.audit_query_repository
aun no existen, por lo que la coleccion falla por import.
"""

import uuid
from datetime import UTC, datetime, timedelta, timezone

import audit
import models
import pytest
from sqlalchemy import event
from src.audit.application.use_cases.list_audit_actions import ListAuditActionsUseCase
from src.audit.application.use_cases.list_audit_logs import ListAuditLogsUseCase
from src.audit.application.use_cases.preview_audit_purge import PreviewAuditPurgeUseCase
from src.audit.infrastructure.audit_query_repository import SqlAlchemyAuditQuery
from src.shared.domain.domain_exceptions import ValidationDomainException

from tests.factories import make_company, make_user

# created_at se guarda como naive UTC (convencion del modelo AuditLog).
BASE = datetime(2026, 3, 10, 12, 0, 0)
# Acciones legacy que siguen apareciendo en eventos antiguos (fuera de AuditAction).
LEGACY_ACTIONS = ("2fa_reset", "create_work_log", "create_work_log_bulk", "update_work_log", "delete_work_log")


def _log(db, *, action="company.updated", actor=None, company=None, target=None, minutes=0):
    row = models.AuditLog(
        action=action,
        actor_user_id=actor.id if actor else None,
        company_id=company.id if company else None,
        target_user_id=target.id if target else None,
        created_at=BASE + timedelta(minutes=minutes),
        extra_data={},
    )
    db.add(row)
    db.commit()
    return row


async def _list(db, **overrides):
    params = {
        "company_id": None,
        "actor_user_id": None,
        "target_user_id": None,
        "action": None,
        "from_date": None,
        "to_date": None,
        "limit": 50,
        "offset": 0,
    }
    params.update(overrides)
    return await ListAuditLogsUseCase(SqlAlchemyAuditQuery(db)).execute(**params)


# --- Multiempresa (R-AUD-07) ---


async def test_company_filter_returns_only_that_company_and_never_companyless_events(db):
    # R-AUD-07: el filtro por empresa aisla; un evento sin empresa nunca aparece bajo un filtro de empresa
    actor = make_user(db, role="admin")
    company_a = make_company(db)
    company_b = make_company(db)
    row_a = _log(db, actor=actor, company=company_a)
    _log(db, actor=actor, company=company_b)
    companyless = _log(db, actor=actor, company=None)

    total, items = await _list(db, company_id=company_a.id)

    ids = [item.id for item in items]
    assert total == 1
    assert ids == [row_a.id]
    assert companyless.id not in ids


async def test_without_company_filter_all_events_are_listed(db):
    # R-AUD-07: sin filtro la consulta de plataforma ve eventos de todas las empresas y los sin empresa
    actor = make_user(db, role="admin")
    company_a = make_company(db)
    company_b = make_company(db)
    _log(db, actor=actor, company=company_a)
    _log(db, actor=actor, company=company_b)
    _log(db, actor=actor, company=None)

    total, items = await _list(db)

    assert total == 3
    assert len(items) == 3


# --- Orden, paginacion y actor_email ---


async def test_items_ordered_by_created_at_desc(db):
    # Contrato #234: orden created_at desc, id desc
    actor = make_user(db, role="admin")
    rows = [_log(db, actor=actor, minutes=m) for m in (0, 5, 5, 10)]
    expected = [row.id for row in sorted(rows, key=lambda r: (r.created_at, r.id), reverse=True)]

    total, items = await _list(db)

    assert total == 4
    assert [item.id for item in items] == expected


async def test_limit_and_offset_paginate_over_filtered_set(db):
    # Contrato #234: limit/offset y total sobre el conjunto filtrado
    actor = make_user(db, role="admin")
    rows = [_log(db, actor=actor, minutes=m) for m in range(5)]
    expected = [row.id for row in sorted(rows, key=lambda r: (r.created_at, r.id), reverse=True)]

    total, items = await _list(db, limit=2, offset=2)

    assert total == 5
    assert [item.id for item in items] == expected[2:4]


async def test_actor_email_comes_only_from_the_actor(db):
    # Contrato #234: actor_email sale solo del actor; None si no hay actor (nunca el email del target)
    actor = make_user(db, role="admin")
    target = make_user(db)
    with_actor = _log(db, actor=actor, target=target, minutes=0)
    without_actor = _log(db, action="2fa_reset", target=target, minutes=5)

    total, items = await _list(db, target_user_id=target.id)

    by_id = {item.id: item for item in items}
    assert total == 2
    assert by_id[with_actor.id].actor_user_id == actor.id
    assert by_id[with_actor.id].actor_email == actor.email
    assert by_id[with_actor.id].actor_email != target.email
    assert by_id[without_actor.id].actor_user_id is None
    assert by_id[without_actor.id].actor_email is None


async def test_target_email_resolves_existing_user_and_is_none_when_missing_or_deleted(db):
    actor = make_user(db, role="admin")
    target = make_user(db)
    deleted_target_id = uuid.uuid4()

    with_target = _log(db, actor=actor, target=target, minutes=0)
    without_target = _log(db, actor=actor, target=None, minutes=5)
    deleted_target_row = models.AuditLog(
        action="user.status_changed",
        actor_user_id=actor.id,
        target_user_id=deleted_target_id,
        created_at=BASE + timedelta(minutes=10),
        extra_data={},
    )
    db.add(deleted_target_row)
    db.commit()

    total, items = await _list(db)

    by_id = {item.id: item for item in items}
    assert total == 3
    assert by_id[with_target.id].target_user_id == target.id
    assert by_id[with_target.id].target_email == target.email
    assert by_id[with_target.id].actor_email == actor.email
    assert by_id[without_target.id].target_user_id is None
    assert by_id[without_target.id].target_email is None
    assert by_id[deleted_target_row.id].target_user_id == deleted_target_id
    assert by_id[deleted_target_row.id].target_email is None


async def test_list_logs_resolves_actor_and_target_emails_in_single_query(db):
    actors = [make_user(db, role="admin") for _ in range(3)]
    targets = [make_user(db) for _ in range(3)]
    rows = [_log(db, actor=actors[i], target=targets[i], minutes=i) for i in range(3)]

    engine = db.get_bind().engine
    statements: list[str] = []

    def _record_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record_sql)
    try:
        total, items = await _list(db)
    finally:
        event.remove(engine, "before_cursor_execute", _record_sql)

    assert total == 3
    by_id = {item.id: item for item in items}
    for i, row in enumerate(rows):
        assert by_id[row.id].actor_email == actors[i].email
        assert by_id[row.id].target_email == targets[i].email

    select_stmts = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    user_queries = [s for s in select_stmts if "users" in s.lower()]
    assert len(user_queries) == 1
    assert len(select_stmts) == 3


# --- Rango de fechas y zona horaria ---


async def test_from_after_to_is_validation_error(db):
    # Contrato #234: mensaje exacto de ValidationDomainException (422 en la API)
    with pytest.raises(ValidationDomainException) as exc:
        await _list(db, from_date=datetime(2026, 3, 11), to_date=datetime(2026, 3, 10))

    assert exc.value.message == "'from' no puede ser posterior a 'to'"


async def test_aware_dates_are_converted_to_utc_naive_before_filtering(db):
    # Contrato #234: from/to con zona horaria se convierten a UTC naive antes de filtrar
    actor = make_user(db, role="admin")
    _log(db, actor=actor, minutes=-90)  # 10:30 UTC, fuera
    inside_1 = _log(db, actor=actor, minutes=-15)  # 11:45 UTC, dentro
    inside_2 = _log(db, actor=actor, minutes=15)  # 12:15 UTC, dentro
    _log(db, actor=actor, minutes=60)  # 13:00 UTC, fuera
    from_date = datetime(2026, 3, 10, 12, 30, tzinfo=timezone(timedelta(hours=1)))  # 11:30 UTC
    to_date = datetime(2026, 3, 10, 12, 30, tzinfo=UTC)

    total, items = await _list(db, from_date=from_date, to_date=to_date)

    assert total == 2
    assert {item.id for item in items} == {inside_1.id, inside_2.id}


async def test_aware_dates_are_compared_in_utc_not_by_wall_clock(db):
    # Contrato #234: 12:00+02:00 (10:00 UTC) no es posterior a 11:00 UTC; no debe fallar
    make_user(db, role="admin")
    from_date = datetime(2026, 3, 10, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    to_date = datetime(2026, 3, 10, 11, 0, tzinfo=UTC)

    total, items = await _list(db, from_date=from_date, to_date=to_date)

    assert total == 0
    assert items == []


# --- Filtros de actor y accion (contrato #234) ---


async def test_action_filter_is_exact_match(db):
    # Contrato #234: filtro por accion exacta (igual que crud.get_audit_logs)
    actor = make_user(db, role="admin")
    exact = _log(db, action="member.added", actor=actor)
    _log(db, action="member.added.extra", actor=actor)
    _log(db, action="member", actor=actor)

    total, items = await _list(db, action="member.added")

    assert total == 1
    assert [item.id for item in items] == [exact.id]


# --- Catalogo de acciones (contrato #234) ---


async def test_actions_catalog_includes_audit_actions_and_legacy_actions(db):
    # Contrato #234: KNOWN actions = AuditAction + LEGACY_ACTIONS, ordenadas y sin duplicados
    actions = await ListAuditActionsUseCase(SqlAlchemyAuditQuery(db)).execute()

    assert set(LEGACY_ACTIONS) <= set(actions)
    assert all(
        value in actions for key, value in vars(audit.AuditAction).items() if key.isupper() and isinstance(value, str)
    )
    assert actions == sorted(actions)
    assert len(actions) == len(set(actions))


# --- Vista previa de purga (R-AUD-28) ---


async def test_purge_preview_counts_old_records_excluding_purge_records(db):
    # R-AUD-28: la vista previa cuenta created_at < before excluyendo los apuntes audit.purged
    actor = make_user(db, role="admin")
    _log(db, action="company.updated", actor=actor, minutes=-60)
    _log(db, action=audit.AuditAction.AUDIT_PURGED, actor=actor, minutes=-30)
    _log(db, action="company.created", actor=actor, minutes=0)  # igual a before: no es anterior
    _log(db, action="member.removed", actor=actor, minutes=30)

    before, count = await PreviewAuditPurgeUseCase(SqlAlchemyAuditQuery(db)).execute(before=BASE)

    assert count == 1
    assert before == BASE.replace(tzinfo=UTC)
    assert before.utcoffset() == timedelta(0)


async def test_purge_preview_future_date_is_validation_error(db):
    # R-AUD-28: no se puede previsualizar una purga con fecha futura
    future_naive_utc = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=2)

    with pytest.raises(ValidationDomainException):
        await PreviewAuditPurgeUseCase(SqlAlchemyAuditQuery(db)).execute(before=future_naive_utc)
