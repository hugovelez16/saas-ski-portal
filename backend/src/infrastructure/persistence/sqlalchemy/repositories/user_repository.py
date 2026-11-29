"""
Implementacion de UserRepositoryPort con SQLAlchemy.

Transacciones: las escrituras hacen commit (o rollback ante error). Por eso el caso de uso debe llamar
a audit.record ANTES de save/disable_two_factor: la entrada de auditoria se confirma en la misma transaccion
que la operacion auditada.
"""

from datetime import UTC, datetime
from typing import List, Optional

import models
from domain.entities.user import User, UserRole
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from infrastructure.persistence.sqlalchemy.mappers.user_mapper import SqlAlchemyUserMapper
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


class SqlAlchemyUserRepository(UserRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _commit_or_rollback(self) -> None:
        try:
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    def _orm_user(self, user_id: str) -> Optional[models.User]:
        return self.db.query(models.User).filter(models.User.id == user_id).first()

    async def get_by_id(self, user_id: str) -> Optional[User]:
        orm_user = self._orm_user(user_id)
        return SqlAlchemyUserMapper.to_domain(orm_user) if orm_user else None

    async def get_by_email(self, email: str) -> Optional[User]:
        orm_user = self.db.query(models.User).filter(func.lower(models.User.email) == email.strip().lower()).first()
        return SqlAlchemyUserMapper.to_domain(orm_user) if orm_user else None

    async def list_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        orm_users = self.db.query(models.User).offset(skip).limit(limit).all()
        return [SqlAlchemyUserMapper.to_domain(u) for u in orm_users]

    async def save(self, user: User) -> User:
        existing = self._orm_user(user.id)
        if existing:
            existing.first_name = user.first_name
            existing.last_name = user.last_name
            existing.email = user.email
            existing.role = models.UserRole.admin if user.role == UserRole.ADMIN else models.UserRole.user
            existing.is_active = user.is_active
            existing.must_change_password = user.must_change_password
            self._commit_or_rollback()
            self.db.refresh(existing)
            return SqlAlchemyUserMapper.to_domain(existing)
        orm_user = SqlAlchemyUserMapper.to_orm(user)
        self.db.add(orm_user)
        self._commit_or_rollback()
        self.db.refresh(orm_user)
        return SqlAlchemyUserMapper.to_domain(orm_user)

    async def update_status(self, user_id: str, is_active: bool) -> Optional[User]:
        existing = self._orm_user(user_id)
        if existing:
            existing.is_active = is_active
            self._commit_or_rollback()
            self.db.refresh(existing)
            return SqlAlchemyUserMapper.to_domain(existing)
        return None

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        # Platform admin = rol admin del sistema (mismo criterio que auth.py).
        if for_update:
            rows = (
                self.db.query(models.User.id)
                .filter(models.User.role == models.UserRole.admin, models.User.is_active.is_(True))
                .order_by(models.User.id)
                .with_for_update()
                .all()
            )
            return len(rows)
        return (
            self.db.query(models.User)
            .filter(models.User.role == models.UserRole.admin, models.User.is_active.is_(True))
            .count()
        )

    async def add(
        self,
        *,
        email: str,
        first_name: Optional[str],
        last_name: Optional[str],
        hashed_password: str,
        must_change_password: bool,
    ) -> User:
        orm_user = models.User(
            email=email,
            first_name=first_name,
            last_name=last_name,
            hashed_password=hashed_password,
            must_change_password=must_change_password,
        )
        self.db.add(orm_user)
        self._commit_or_rollback()
        self.db.refresh(orm_user)
        return SqlAlchemyUserMapper.to_domain(orm_user)

    async def get_password_hash(self, user_id: str) -> Optional[str]:
        orm_user = self._orm_user(user_id)
        return orm_user.hashed_password if orm_user else None

    async def set_password(self, user_id: str, hashed_password: str, *, must_change_password: bool) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.hashed_password = hashed_password
        orm_user.must_change_password = must_change_password
        self._commit_or_rollback()

    async def disable_two_factor(self, user_id: str) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.is_2fa_enabled = False
        orm_user.otp_secret = None
        self.db.query(models.UserSession).filter(
            models.UserSession.user_id == orm_user.id, models.UserSession.is_active.is_(True)
        ).update({"is_active": False, "revoked_at": datetime.now(UTC)}, synchronize_session=False)
        self._commit_or_rollback()

    async def get_otp_secret(self, user_id: str) -> Optional[str]:
        orm_user = self._orm_user(user_id)
        return orm_user.otp_secret if orm_user else None

    async def set_two_factor_secret(self, user_id: str, encrypted_secret: str) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.otp_secret = encrypted_secret
        orm_user.is_2fa_enabled = False
        self._commit_or_rollback()

    async def enable_two_factor(self, user_id: str) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.is_2fa_enabled = True
        self._commit_or_rollback()

    async def clear_two_factor(self, user_id: str) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.is_2fa_enabled = False
        orm_user.otp_secret = None
        self._commit_or_rollback()
