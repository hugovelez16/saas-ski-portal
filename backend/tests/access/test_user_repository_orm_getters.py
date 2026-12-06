"""Getters sincronos de SqlAlchemyUserRepository que devuelven la entidad ORM models.User (#235).

Sustituyen a las funciones de crud.py que consultaban usuarios por id y por email. El email se normaliza
(strip y minusculas) igual que en el resto del repositorio; la comparacion es sobre func.lower(users.email).
"""

import uuid

import models
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository

from tests.factories import make_user


# #235: busqueda por id; devuelve la entidad ORM del usuario existente.
def test_get_orm_by_id_returns_existing_user(db):
    user = make_user(db)
    repository = SqlAlchemyUserRepository(db)

    found = repository.get_orm_by_id(str(user.id))

    assert found is not None
    assert found.id == user.id
    assert found.email == user.email


# #235: un id inexistente devuelve None, sin lanzar excepcion.
def test_get_orm_by_id_unknown_returns_none(db):
    make_user(db)
    repository = SqlAlchemyUserRepository(db)

    assert repository.get_orm_by_id(str(uuid.uuid4())) is None


# #235: la busqueda por email ignora mayusculas y espacios de los extremos.
def test_get_orm_by_email_ignores_case_and_surrounding_spaces(db):
    user = make_user(db, email="ana.lopez@escuela-norte.es")
    repository = SqlAlchemyUserRepository(db)

    found = repository.get_orm_by_email("  Ana.Lopez@Escuela-Norte.ES  ")

    assert found is not None
    assert found.id == user.id


# #235: un email sin usuario devuelve None.
def test_get_orm_by_email_unknown_returns_none(db):
    make_user(db, email="existente@escuela-norte.es")
    repository = SqlAlchemyUserRepository(db)

    assert repository.get_orm_by_email("nadie@escuela-norte.es") is None


# #235: los getters devuelven models.User (ORM), no la entidad de dominio de src/access.
def test_getters_return_orm_model_instances(db):
    user = make_user(db, email="orm.check@escuela-norte.es")
    repository = SqlAlchemyUserRepository(db)

    by_id = repository.get_orm_by_id(str(user.id))
    by_email = repository.get_orm_by_email("orm.check@escuela-norte.es")

    assert isinstance(by_id, models.User)
    assert isinstance(by_email, models.User)
