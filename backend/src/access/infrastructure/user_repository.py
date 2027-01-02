"""
Implementacion de UserRepositoryPort con SQLAlchemy.

Transacciones: las escrituras hacen commit (o rollback ante error). Por eso el caso de uso debe llamar
a audit.record ANTES de save/disable_two_factor: la entrada de auditoria se confirma en la misma transaccion
que la operacion auditada.
"""

from datetime import UTC, datetime
from typing import List, Optional

import models
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.access.domain.entities.user import User, UserRole
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.infrastructure.user_mapper import SqlAlchemyUserMapper
from src.shared.domain.domain_exceptions import ConflictException
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


class SqlAlchemyUserRepository(UserRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _commit_or_rollback(self, *, commit: bool = True) -> None:
        try:
            commit_or_rollback(self.db, commit=commit)
        except IntegrityError as exc:
            original = getattr(exc, "orig", None)
            diagnostic = getattr(original, "diag", None)
            constraint_name = getattr(diagnostic, "constraint_name", None)
            if constraint_name in {"uq_users_email_lower", "users_email_key"} or any(
                marker in str(original).lower() for marker in ("users.email", "uq_users_email_lower")
            ):
                raise ConflictException("Email already registered") from exc
            raise

    def _user_query(self, user_id: str, *, for_update: bool = False):
        query = self.db.query(models.User).filter(models.User.id == user_id)
        if for_update:
            query = query.populate_existing().with_for_update()
        return query

    def _orm_user(self, user_id: str, *, for_update: bool = False) -> Optional[models.User]:
        return self._user_query(user_id, for_update=for_update).first()

    async def get_by_id(self, user_id: str, *, for_update: bool = False) -> Optional[User]:
        orm_user = self._orm_user(user_id, for_update=for_update)
        return SqlAlchemyUserMapper.to_domain(orm_user) if orm_user else None

    def get_orm_by_id(self, user_id: str) -> Optional[models.User]:
        """Entidad ORM por id. Sincrona: la usan adaptadores que necesitan models.User (auth.py)."""
        return self._orm_user(user_id)

    def get_orm_by_email(self, email: str) -> Optional[models.User]:
        """Entidad ORM por email (sin distinguir mayusculas ni espacios de los extremos).

        Sincrona: la usan adaptadores que necesitan models.User (scripts/grant_platform_admin.py).
        """
        return self.db.query(models.User).filter(func.lower(models.User.email) == email.strip().lower()).first()

    async def get_by_email(self, email: str) -> Optional[User]:
        orm_user = self.get_orm_by_email(email)
        return SqlAlchemyUserMapper.to_domain(orm_user) if orm_user else None

    async def get_by_google_sub(self, subject: str) -> Optional[User]:
        orm_user = self.db.query(models.User).filter(models.User.google_sub == subject).first()
        return SqlAlchemyUserMapper.to_domain(orm_user) if orm_user else None

    async def link_google_sub(self, user_id: str, subject: str, *, commit: bool = True) -> bool:
        # UPDATE condicionado a `google_sub` nulo: dos accesos simultaneos con sub distintos no pueden ligar ambos.
        try:
            updated = (
                self.db.query(models.User)
                .filter(models.User.id == user_id, models.User.google_sub.is_(None))
                .update({models.User.google_sub: subject}, synchronize_session="fetch")
            )
            commit_or_rollback(self.db, commit=commit)
        except IntegrityError:
            # El sub ya esta ligado a otra cuenta (uq_users_google_sub): se revierte la transaccion entera.
            self.db.rollback()
            return False
        if updated == 1:
            return True
        stored = self.db.query(models.User.google_sub).filter(models.User.id == user_id).scalar()
        return stored == subject

    async def list_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        orm_users = (
            self.db.query(models.User)
            .order_by(models.User.created_at, models.User.id)
            .offset(skip)
            .limit(limit)
            .all()
        )
        return [SqlAlchemyUserMapper.to_domain(u) for u in orm_users]

    async def save(self, user: User) -> User:
        existing = self._orm_user(user.id)
        if existing:
            existing.first_name = user.first_name
            existing.last_name = user.last_name
            existing.email = user.email.strip().lower()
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
        has_password: bool = True,
        verified: bool = True,
        commit: bool = True,
    ) -> User:
        orm_user = models.User(
            email=email.strip().lower(),
            first_name=first_name,
            last_name=last_name,
            hashed_password=hashed_password,
            must_change_password=must_change_password,
            has_password=has_password,
            email_verified_at=datetime.now(UTC) if verified else None,
        )
        self.db.add(orm_user)
        self._commit_or_rollback(commit=commit)
        self.db.refresh(orm_user)
        return SqlAlchemyUserMapper.to_domain(orm_user)

    async def rollback(self) -> None:
        self.db.rollback()

    async def release_locks(self) -> None:
        self.db.rollback()

    async def mark_email_verified(self, user_id: str, verified_at: datetime, *, commit: bool = True) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None or orm_user.email_verified_at is not None:
            return
        orm_user.email_verified_at = verified_at
        self._commit_or_rollback(commit=commit)

    async def get_password_hash(self, user_id: str) -> Optional[str]:
        orm_user = self._orm_user(user_id)
        return orm_user.hashed_password if orm_user else None

    async def set_password(
        self,
        user_id: str,
        hashed_password: str,
        *,
        must_change_password: bool,
        keep_refresh_token_hash: Optional[str] = None,
    ) -> None:
        orm_user = self._orm_user(user_id)
        if orm_user is None:
            return
        orm_user.hashed_password = hashed_password
        orm_user.must_change_password = must_change_password
        orm_user.has_password = True
        try:
            sessions_query = self.db.query(models.UserSession).filter(
                models.UserSession.user_id == orm_user.id,
                models.UserSession.is_active.is_(True),
            )
            if keep_refresh_token_hash:
                # Import diferido: auth.py importa este modulo y un import de nivel superior haria un ciclo.
                import auth

                now = datetime.now(UTC)
                # Sin NOT/!= sobre previous_refresh_token_hash: con NULL esa condicion no es verdadera.
                # correlate(None) evita que SQLAlchemy correlacione la subconsulta con el UPDATE de la misma tabla.
                keep_ids = (
                    select(models.UserSession.id)
                    .where(
                        models.UserSession.user_id == orm_user.id,
                        or_(
                            models.UserSession.refresh_token_hash == keep_refresh_token_hash,
                            and_(*auth.grace_session_filters(keep_refresh_token_hash, now)),
                        ),
                    )
                    .correlate(None)
                )
                sessions_query = sessions_query.filter(models.UserSession.id.notin_(keep_ids))
            sessions_query.update(
                {"is_active": False, "revoked_at": datetime.now(UTC)},
                synchronize_session=False,
            )
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise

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
