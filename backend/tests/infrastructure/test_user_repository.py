from types import SimpleNamespace

import models
import pytest
from domain.exceptions.domain_exceptions import ConflictException
from infrastructure.persistence.sqlalchemy.repositories.user_repository import SqlAlchemyUserRepository
from sqlalchemy import update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from tests.factories import make_user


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


async def test_get_by_id_for_update_refreshes_stale_identity_map_row(db):
    """#215: for_update=True usa populate_existing() para no devolver atributos rancios del identity_map."""
    user = make_user(db)
    repository = SqlAlchemyUserRepository(db)

    loaded = await repository.get_by_id(str(user.id))
    assert loaded is not None and loaded.first_name == "Test"

    db.execute(
        update(models.User).where(models.User.id == user.id).values(first_name="Berta"),
        execution_options={"synchronize_session": False},
    )

    refreshed = await repository.get_by_id(str(user.id), for_update=True)
    assert refreshed is not None and refreshed.first_name == "Berta"


def test_user_query_compiles_for_update_only_when_requested(db):
    """#215: la consulta de usuario compila FOR UPDATE en PostgreSQL solo cuando for_update=True."""
    repository = SqlAlchemyUserRepository(db)
    user = make_user(db)

    sql_plain = str(repository._user_query(str(user.id), for_update=False).statement.compile(dialect=postgresql.dialect()))
    sql_locked = str(repository._user_query(str(user.id), for_update=True).statement.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE" not in sql_plain
    assert "FOR UPDATE" in sql_locked
