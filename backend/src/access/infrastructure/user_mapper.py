"""
Mapeador de persistencia para User entre SQLAlchemy ORM y Entidades de Dominio.
"""

from datetime import UTC
from typing import Optional

import models

from src.access.domain.entities.user import User, UserRole


def _ensure_utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class SqlAlchemyUserMapper:
    @staticmethod
    def to_domain(orm_user: models.User) -> User:
        role_enum = UserRole.ADMIN if orm_user.role == models.UserRole.admin else UserRole.USER
        return User(
            id=str(orm_user.id),
            email=orm_user.email,
            first_name=orm_user.first_name or "",
            last_name=orm_user.last_name or "",
            is_active=bool(orm_user.is_active),
            role=role_enum,
            must_change_password=bool(orm_user.must_change_password),
            has_password=bool(getattr(orm_user, "has_password", True)),
            is_2fa_enabled=bool(orm_user.is_2fa_enabled),
            has_otp_secret=bool(orm_user.otp_secret),
            email_verified_at=_ensure_utc(getattr(orm_user, "email_verified_at", None)),
            google_sub=getattr(orm_user, "google_sub", None),
            created_at=orm_user.created_at,
        )

    @staticmethod
    def to_orm(domain_user: User, hashed_password: Optional[str] = None) -> models.User:
        role_orm = models.UserRole.admin if domain_user.role == UserRole.ADMIN else models.UserRole.user
        kwargs = {
            "id": domain_user.id,
            "email": domain_user.email,
            "first_name": domain_user.first_name,
            "last_name": domain_user.last_name,
            "is_active": domain_user.is_active,
            "role": role_orm,
            "must_change_password": domain_user.must_change_password,
            "has_password": domain_user.has_password,
            "is_2fa_enabled": domain_user.is_2fa_enabled,
            "email_verified_at": _ensure_utc(domain_user.email_verified_at),
            "google_sub": domain_user.google_sub,
        }
        if hashed_password:
            kwargs["hashed_password"] = hashed_password
        return models.User(**kwargs)
