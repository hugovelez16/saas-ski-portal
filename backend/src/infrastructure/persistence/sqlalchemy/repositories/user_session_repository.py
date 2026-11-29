"""Implementacion SQLAlchemy de `UserSessionRepositoryPort`."""

from datetime import UTC, datetime
from typing import List, Optional
from uuid import UUID

import auth
import models
from domain.entities.user_session import UserSession
from domain.ports.repositories.user_session_repository_port import UserSessionRepositoryPort
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def _to_domain(orm: models.UserSession) -> UserSession:
    return UserSession(
        id=str(orm.id),
        user_id=str(orm.user_id),
        device_name=orm.device_name,
        ip_address=orm.ip_address,
        is_active=bool(orm.is_active),
        last_active=orm.last_active,
        created_at=orm.created_at,
        expires_at=orm.expires_at,
        revoked_at=orm.revoked_at,
    )


class SqlAlchemyUserSessionRepository(UserSessionRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _commit_or_rollback(self) -> None:
        try:
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise

    async def create(
        self,
        *,
        user_id: str,
        refresh_token: str,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> UserSession:
        orm = auth.create_session(
            self.db,
            user_id=user_id,
            refresh_token=refresh_token,
            device_name=device_name,
            ip_address=ip_address,
        )
        return _to_domain(orm)

    async def rotate(
        self,
        *,
        old_refresh_token: Optional[str],
        user_id: str,
        refresh_token: str,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> UserSession:
        try:
            if old_refresh_token:
                auth.revoke_session(self.db, old_refresh_token, commit=False)
            orm = auth.create_session(
                self.db,
                user_id=user_id,
                refresh_token=refresh_token,
                device_name=device_name,
                ip_address=ip_address,
                commit=False,
            )
            self.db.commit()
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return _to_domain(orm)

    async def get_active_by_refresh_token(self, refresh_token: str) -> Optional[UserSession]:
        orm = auth.get_session_by_token(self.db, refresh_token)
        return _to_domain(orm) if orm else None

    async def revoke_by_refresh_token(self, refresh_token: str) -> bool:
        return auth.revoke_session(self.db, refresh_token) is not None

    async def list_active_for_user(self, user_id: str) -> List[UserSession]:
        now = datetime.now(UTC)
        rows = (
            self.db.query(models.UserSession)
            .filter(
                models.UserSession.user_id == user_id,
                models.UserSession.is_active.is_(True),
                models.UserSession.revoked_at.is_(None),
                or_(models.UserSession.expires_at.is_(None), models.UserSession.expires_at > now),
            )
            .all()
        )
        return [_to_domain(row) for row in rows]

    async def revoke_by_id_for_user(self, session_id: str, user_id: str) -> bool:
        try:
            session_uuid = UUID(str(session_id))
        except (ValueError, TypeError):
            return False

        orm = (
            self.db.query(models.UserSession)
            .filter(models.UserSession.id == session_uuid, models.UserSession.user_id == user_id)
            .first()
        )
        if not orm:
            return False

        orm.is_active = False
        orm.revoked_at = datetime.now(UTC)
        self._commit_or_rollback()
        return True
