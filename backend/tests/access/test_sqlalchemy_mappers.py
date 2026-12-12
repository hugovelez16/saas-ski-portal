"""
Pruebas para mapeadores de persistencia SQLAlchemy (User).
"""

import secrets

from src.access.domain.entities.user import User, UserRole
from src.access.infrastructure.user_mapper import SqlAlchemyUserMapper


def test_user_mapper_bidirectional():
    user = User(
        id="usr-123",
        email="test@vesotel.com",
        first_name="Carlos",
        last_name="Gomez",
        is_active=True,
        role=UserRole.ADMIN,
        must_change_password=False,
    )

    hashed = secrets.token_urlsafe()
    orm_model = SqlAlchemyUserMapper.to_orm(user, hashed_password=hashed)
    assert orm_model.id == "usr-123"
    assert orm_model.email == "test@vesotel.com"
    assert orm_model.hashed_password == hashed

    domain_entity = SqlAlchemyUserMapper.to_domain(orm_model)
    assert domain_entity.id == user.id
    assert domain_entity.email == user.email
    assert domain_entity.role == UserRole.ADMIN
    assert domain_entity.full_name == "Carlos Gomez"
    assert domain_entity.has_password is True


def test_user_mapper_preserves_has_password_false():
    user = User(
        id="usr-google",
        email="google@vesotel.com",
        has_password=False,
        google_sub="sub-123",
    )

    orm_model = SqlAlchemyUserMapper.to_orm(user, hashed_password=secrets.token_urlsafe())
    assert orm_model.has_password is False

    domain_entity = SqlAlchemyUserMapper.to_domain(orm_model)
    assert domain_entity.has_password is False
    assert domain_entity.google_sub == "sub-123"
