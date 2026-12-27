import os
import secrets
import uuid
from types import SimpleNamespace

import models
import psycopg2.errors
import pytest
from database import Base
from sqlalchemy import create_engine, text, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.shared.domain.domain_exceptions import ConflictException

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


@pytest.fixture
def scratch_engine():
    """Base PostgreSQL desechable en el mismo servidor de test, con el esquema creado con Base.metadata.create_all.
    Aislada de la base de test compartida: los workers de pytest -n auto no ven los usuarios confirmados por los
    tests de bloqueo. Al final dispone el engine y borra la base entera con DROP DATABASE ... WITH (FORCE)."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    db_name = f"{url.database}_lock_{uuid.uuid4().hex[:8]}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    engine = None
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
        engine = create_engine(url.set(database=db_name))
        Base.metadata.create_all(engine)
        yield engine
    finally:
        if engine is not None:
            engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'))
        admin.dispose()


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


@pytest.mark.postgres
async def test_for_update_lock_blocks_second_session_until_first_commits(scratch_engine):
    """#215, R-ACC-32: get_by_id(for_update=True) bloquea la fila en PostgreSQL. Otra sesion falla con
    LockNotAvailable bajo lock_timeout y, tras el commit de la primera, relee el valor nuevo bajo bloqueo.
    Usa sesiones independientes sobre `scratch_engine` (base desechable propia, no la fixture `db`, que envuelve
    todo en una transaccion revertida, ni la base de test compartida). La base entera se borra al terminar."""
    email = f"lock-{secrets.token_hex(8)}@test.com"
    setup = Session(bind=scratch_engine)
    try:
        user = make_user(setup, email=email)
        user_id = str(user.id)
    finally:
        setup.close()

    sess_a = Session(bind=scratch_engine)
    sess_b = Session(bind=scratch_engine)
    try:
        locked_a = await SqlAlchemyUserRepository(sess_a).get_by_id(user_id, for_update=True)
        assert locked_a is not None

        sess_b.execute(text("SET LOCAL lock_timeout = '500ms'"))
        with pytest.raises(OperationalError) as exc_info:
            await SqlAlchemyUserRepository(sess_b).get_by_id(user_id, for_update=True)
        assert isinstance(exc_info.value.orig, psycopg2.errors.LockNotAvailable)
        sess_b.rollback()

        orm_a = sess_a.query(models.User).filter(models.User.id == user_id).one()
        orm_a.first_name = "Berta"
        sess_a.commit()

        refreshed = await SqlAlchemyUserRepository(sess_b).get_by_id(user_id, for_update=True)
        assert refreshed is not None and refreshed.first_name == "Berta"
        sess_b.rollback()
    finally:
        sess_a.rollback()
        sess_a.close()
        sess_b.rollback()
        sess_b.close()


@pytest.mark.postgres
async def test_count_for_update_locks_platform_admin_rows_until_commit(scratch_engine):
    """#237, R-ACC-32: count_active_platform_admins(for_update=True) bloquea a los PA activos en PostgreSQL. Otra
    sesion que pide get_by_id(for_update=True) sobre ese PA falla con LockNotAvailable hasta el commit de la primera.
    Usa sesiones independientes sobre `scratch_engine` (base desechable propia, no la fixture `db` ni la base de
    test compartida). La base entera se borra al terminar."""
    email = f"pa-lock-{secrets.token_hex(8)}@test.com"
    setup = Session(bind=scratch_engine)
    try:
        admin = make_user(setup, email=email, role="admin", password=secrets.token_urlsafe(16))
        admin_id = str(admin.id)
    finally:
        setup.close()

    sess_a = Session(bind=scratch_engine)
    sess_b = Session(bind=scratch_engine)
    try:
        active_admins = await SqlAlchemyUserRepository(sess_a).count_active_platform_admins(for_update=True)
        assert active_admins >= 1

        sess_b.execute(text("SET LOCAL lock_timeout = '500ms'"))
        with pytest.raises(OperationalError) as exc_info:
            await SqlAlchemyUserRepository(sess_b).get_by_id(admin_id, for_update=True)
        assert isinstance(exc_info.value.orig, psycopg2.errors.LockNotAvailable)
        sess_b.rollback()
    finally:
        sess_a.rollback()
        sess_a.close()
        sess_b.rollback()
        sess_b.close()
