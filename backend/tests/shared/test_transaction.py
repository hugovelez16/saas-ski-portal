"""Utilidad compartida de transaccion `commit_or_rollback` (#237, R-ACC-32)."""

import pytest
from sqlalchemy.exc import SQLAlchemyError
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


class _CountingSession:
    """Doble de Session: cuenta flush, commit y rollback y puede fallar en flush."""

    def __init__(self, flush_error: Exception | None = None):
        self.flush_error = flush_error
        self.flush_calls = 0
        self.commit_calls = 0
        self.rollback_calls = 0

    def flush(self):
        self.flush_calls += 1
        if self.flush_error is not None:
            raise self.flush_error

    def commit(self):
        self.commit_calls += 1

    def rollback(self):
        self.rollback_calls += 1


def test_commit_false_flushes_without_committing():
    """R-ACC-32: con commit=False la unidad de trabajo queda en la transaccion del llamador (flush, sin commit)."""
    db = _CountingSession()

    commit_or_rollback(db, commit=False)

    assert db.flush_calls == 1
    assert db.commit_calls == 0
    assert db.rollback_calls == 0


def test_flush_error_with_commit_false_rolls_back_and_reraises():
    """R-ACC-32: un SQLAlchemyError en el flush revierte la sesion y se relanza al llamador."""
    error = SQLAlchemyError("fallo de flush")
    db = _CountingSession(flush_error=error)

    with pytest.raises(SQLAlchemyError) as exc_info:
        commit_or_rollback(db, commit=False)

    assert exc_info.value is error
    assert db.rollback_calls == 1
    assert db.commit_calls == 0
