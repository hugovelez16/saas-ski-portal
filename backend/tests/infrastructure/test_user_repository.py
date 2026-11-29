from types import SimpleNamespace

import pytest
from domain.exceptions.domain_exceptions import ConflictException
from infrastructure.persistence.sqlalchemy.repositories.user_repository import SqlAlchemyUserRepository
from sqlalchemy.exc import IntegrityError


class _Session:
    def __init__(self, error):
        self.error = error
        self.rollback_calls = 0

    def commit(self):
        raise self.error

    def rollback(self):
        self.rollback_calls += 1


def _integrity_error(original):
    return IntegrityError("INSERT", {}, original)


def test_user_repository_converts_duplicate_functional_index_error_and_rolls_back():
    session = _Session(_integrity_error(Exception("UNIQUE constraint failed: index 'uq_users_email_lower'")))
    repository = SqlAlchemyUserRepository(session)

    with pytest.raises(ConflictException, match="Email already registered"):
        repository._commit_or_rollback()

    assert session.rollback_calls == 1


def test_user_repository_reraises_unrelated_integrity_error_after_rollback():
    error = _integrity_error(Exception("FOREIGN KEY constraint failed"))
    session = _Session(error)
    repository = SqlAlchemyUserRepository(session)

    with pytest.raises(IntegrityError) as exc_info:
        repository._commit_or_rollback()

    assert exc_info.value is error
    assert session.rollback_calls == 1


@pytest.mark.parametrize("constraint_name", ["uq_users_email_lower", "users_email_key"])
def test_user_repository_converts_postgresql_email_constraint_errors(constraint_name):
    original = SimpleNamespace(diag=SimpleNamespace(constraint_name=constraint_name))
    session = _Session(_integrity_error(original))
    repository = SqlAlchemyUserRepository(session)

    with pytest.raises(ConflictException, match="Email already registered"):
        repository._commit_or_rollback()

    assert session.rollback_calls == 1
