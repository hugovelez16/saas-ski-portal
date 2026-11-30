"""Repositorio SQLAlchemy para `email_verification_tokens`."""

from datetime import datetime
from typing import Optional

import models
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.access.domain.entities.email_verification import EmailVerificationToken, ensure_utc
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort


class SqlAlchemyEmailVerificationMapper:
    @staticmethod
    def to_domain(orm: models.EmailVerificationToken) -> EmailVerificationToken:
        return EmailVerificationToken(
            id=str(orm.id),
            user_id=str(orm.user_id),
            token_hash=orm.token_hash,
            expires_at=ensure_utc(orm.expires_at),
            used_at=ensure_utc(orm.used_at) if orm.used_at is not None else None,
            created_at=ensure_utc(orm.created_at) if orm.created_at is not None else None,
        )

    @staticmethod
    def to_orm(entity: EmailVerificationToken) -> models.EmailVerificationToken:
        kwargs = {
            "id": entity.id,
            "user_id": entity.user_id,
            "token_hash": entity.token_hash,
            "expires_at": ensure_utc(entity.expires_at),
            "used_at": ensure_utc(entity.used_at) if entity.used_at is not None else None,
        }
        if entity.created_at is not None:
            kwargs["created_at"] = ensure_utc(entity.created_at)
        return models.EmailVerificationToken(**kwargs)


class SqlAlchemyEmailVerificationRepository(EmailVerificationRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def create_token(
        self, token: EmailVerificationToken, *, commit: bool = True
    ) -> EmailVerificationToken:
        orm = SqlAlchemyEmailVerificationMapper.to_orm(token)
        try:
            self.db.add(orm)
            if commit:
                self.db.commit()
                self.db.refresh(orm)
            else:
                self.db.flush()
            return SqlAlchemyEmailVerificationMapper.to_domain(orm)
        except SQLAlchemyError:
            self.db.rollback()
            raise

    async def get_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> Optional[EmailVerificationToken]:
        query = self.db.query(models.EmailVerificationToken).filter(
            models.EmailVerificationToken.token_hash == token_hash
        )
        if for_update:
            query = query.with_for_update().populate_existing()
        orm = query.first()
        return SqlAlchemyEmailVerificationMapper.to_domain(orm) if orm else None

    async def invalidate_active_for_user(
        self, user_id: str, *, used_at: datetime, commit: bool = True
    ) -> None:
        try:
            self.db.query(models.EmailVerificationToken).filter(
                models.EmailVerificationToken.user_id == user_id,
                models.EmailVerificationToken.used_at.is_(None),
            ).update({"used_at": ensure_utc(used_at)}, synchronize_session=False)
            if commit:
                self.db.commit()
            else:
                self.db.flush()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    async def mark_used(self, token_id: str, *, used_at: datetime, commit: bool = True) -> None:
        orm = (
            self.db.query(models.EmailVerificationToken)
            .filter(models.EmailVerificationToken.id == token_id)
            .first()
        )
        if orm is None:
            return
        try:
            orm.used_at = ensure_utc(used_at)
            if commit:
                self.db.commit()
            else:
                self.db.flush()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    async def commit(self) -> None:
        try:
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    async def rollback(self) -> None:
        self.db.rollback()
