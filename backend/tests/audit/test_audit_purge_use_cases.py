"""
Caso de uso de purga de auditoria (#234): PurgeAuditLogsUseCase sobre SQLite en memoria, con un
fake de AuditLogPort que cuenta commits para comprobar la atomicidad (R-AUD-01).

Fase roja: los modulos src.audit.application y src.audit.infrastructure.audit_query_repository
aun no existen, por lo que la coleccion falla por import.
"""

import uuid
from datetime import UTC, datetime, timedelta

import audit
import models
import pytest
from src.audit.application.use_cases.purge_audit_logs import PurgeAuditLogsUseCase
from src.audit.domain.constants import AUDIT_PURGED_ACTION
from src.audit.domain.ports.audit_port import AuditLogPort
from src.audit.infrastructure.audit_query_repository import SqlAlchemyAuditQuery
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.shared.domain.domain_exceptions import ValidationDomainException

from tests.factories import make_user

# created_at se guarda como naive UTC; BEFORE es el mismo instante en UTC aware (lo que recibe el caso de uso).
BASE = datetime(2026, 3, 10, 12, 0, 0)
BEFORE = datetime(2026, 3, 10, 12, 0, 0, tzinfo=UTC)


def _log(db, *, action="company.updated", actor=None, minutes=0):
    row = models.AuditLog(
        action=action,
        actor_user_id=actor.id if actor else None,
        created_at=BASE + timedelta(minutes=minutes),
        extra_data={},
    )
    db.add(row)
    db.commit()
    return row


class _CountingAuditLog(AuditLogPort):
    """Doble de AuditLogPort: registra commits y puede fallar en record()."""

    def __init__(self, fail_on_record: bool = False):
        self.fail_on_record = fail_on_record
        self.records: list[dict] = []
        self.commits = 0

    async def record(self, **kwargs):
        if self.fail_on_record:
            raise RuntimeError("fallo al registrar la auditoria (fake)")
        self.records.append(kwargs)
        return uuid.uuid4()

    async def commit(self) -> None:
        self.commits += 1


class _TrackingAuditQuery(SqlAlchemyAuditQuery):
    """Repositorio real de consulta que anota si se ha ejecutado la purga (no tiene commit propio)."""

    def __init__(self, db):
        super().__init__(db)
        self.purge_calls = 0

    async def purge(self, **kwargs):
        self.purge_calls += 1
        return await super().purge(**kwargs)


def _use_case(db, audit_log):
    return PurgeAuditLogsUseCase(SqlAlchemyAuditQuery(db), audit_log)


# --- Constantes ---


def test_audit_purged_action_matches_audit_enum():
    # R-AUD-28: la accion del apunte de purga es la del enum AuditAction
    assert AUDIT_PURGED_ACTION == audit.AuditAction.AUDIT_PURGED


# --- Validacion de fecha (R-AUD-28) ---


async def test_purge_future_date_is_validation_error_and_deletes_nothing(db):
    # R-AUD-28: la fecha limite no puede ser futura; no se borra nada
    actor = make_user(db, role="admin")
    _log(db, minutes=-60)
    future = datetime.now(UTC) + timedelta(days=2)
    audit_log = _CountingAuditLog()

    with pytest.raises(ValidationDomainException) as exc:
        await _use_case(db, audit_log).execute(actor_id=actor.id, before=future, reason=None)

    assert exc.value.message == "La fecha limite no puede ser futura"
    assert db.query(models.AuditLog).count() == 1
    assert audit_log.records == []
    assert audit_log.commits == 0


# --- Borrado y apunte de purga (R-AUD-28) ---


async def test_purge_deletes_old_records_but_keeps_purge_records_and_newer_ones(db):
    # R-AUD-28: borra created_at < before salvo audit.purged; el limite exacto y los posteriores se conservan
    actor = make_user(db, role="admin")
    old = _log(db, action="company.updated", actor=actor, minutes=-60)
    old_purge = _log(db, action=AUDIT_PURGED_ACTION, actor=actor, minutes=-30)
    exact_cutoff = _log(db, action="company.created", actor=actor, minutes=0)
    newer = _log(db, action="member.removed", actor=actor, minutes=30)
    old_id, old_purge_id, exact_id, newer_id = old.id, old_purge.id, exact_cutoff.id, newer.id

    result = await _use_case(db, SqlAlchemyAuditLog(db)).execute(
        actor_id=actor.id, before=BEFORE, reason="Limpieza anual"
    )

    assert result.deleted_count == 1
    remaining = {row.id for row in db.query(models.AuditLog).all()}
    assert old_id not in remaining
    assert old_purge_id in remaining
    assert exact_id in remaining
    assert newer_id in remaining


async def test_purge_result_has_aware_utc_before_count_and_audit_id(db):
    # R-AUD-28: el resultado devuelve before en UTC aware, deleted_count y el id del apunte de purga
    actor = make_user(db, role="admin")
    _log(db, minutes=-60)
    _log(db, minutes=-5)

    result = await _use_case(db, SqlAlchemyAuditLog(db)).execute(actor_id=actor.id, before=BEFORE, reason=None)

    assert result.before == BEFORE
    assert result.before.utcoffset() == timedelta(0)
    assert result.deleted_count == 2
    assert isinstance(result.audit_log_id, uuid.UUID)


async def test_purge_writes_audit_purged_record_with_before_and_count(db):
    # R-AUD-28: el apunte audit.purged guarda before ISO UTC y deleted_count en new_value y extra
    actor = make_user(db, role="admin")
    _log(db, minutes=-60)
    _log(db, minutes=-30)

    result = await _use_case(db, SqlAlchemyAuditLog(db)).execute(
        actor_id=actor.id, before=BEFORE, reason="Limpieza anual"
    )

    record = db.get(models.AuditLog, result.audit_log_id)
    expected = {"before": BEFORE.isoformat(), "deleted_count": 2}
    assert record is not None
    assert record.action == AUDIT_PURGED_ACTION
    assert record.actor_user_id == actor.id
    assert record.reason == "Limpieza anual"
    assert record.new_value == expected
    assert record.extra_data == expected


# --- Atomicidad (R-AUD-01) ---


async def test_purge_propagates_audit_failure_and_does_not_commit(db):
    # R-AUD-01: si la auditoria falla, la purga no se confirma: la excepcion sale y no hay commit
    actor = make_user(db, role="admin")
    _log(db, minutes=-60)
    query = _TrackingAuditQuery(db)
    audit_log = _CountingAuditLog(fail_on_record=True)
    use_case = PurgeAuditLogsUseCase(query, audit_log)

    with pytest.raises(RuntimeError, match="fallo al registrar la auditoria"):
        await use_case.execute(actor_id=actor.id, before=BEFORE, reason=None)

    assert query.purge_calls == 1
    assert audit_log.commits == 0
