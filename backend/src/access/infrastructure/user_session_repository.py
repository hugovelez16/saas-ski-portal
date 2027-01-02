"""Implementacion SQLAlchemy de `UserSessionRepositoryPort`."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import List, Optional
from uuid import UUID

import auth
import models
from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.user_session_repository_port import UserSessionAdminPort, UserSessionRepositoryPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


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


class SqlAlchemyUserSessionRepository(UserSessionRepositoryPort, UserSessionAdminPort):
    def __init__(self, db: Session):
        self.db = db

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
    ) -> Optional[UserSession]:
        try:
            if old_refresh_token:
                old = auth.get_session_by_token(self.db, old_refresh_token)
                now = datetime.now(UTC)
                # UPDATE condicional: si otra peticion cerro la sesion tras leerla, no se crea la nueva.
                revoked = old is not None and (
                    self.db.query(models.UserSession)
                    .filter(models.UserSession.id == old.id, *auth.live_session_filters(now))
                    .update({"is_active": False, "revoked_at": now}, synchronize_session=False)
                )
                if not revoked:
                    self.db.rollback()
                    return None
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
            .filter(models.UserSession.user_id == user_id, *auth.live_session_filters(now))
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
        commit_or_rollback(self.db)
        return True

    async def rotate_in_place(self, *, refresh_token: str, new_refresh_token: str) -> bool:
        # Un solo UPDATE condicional (compare-and-swap): si dos peticiones llegan a la vez, solo una filtra la fila.
        now = datetime.now(UTC)
        old_hash = auth.hash_refresh_token(refresh_token)
        try:
            updated = (
                self.db.query(models.UserSession)
                .filter(models.UserSession.refresh_token_hash == old_hash, *auth.live_session_filters(now))
                .update(
                    {
                        "refresh_token_hash": auth.hash_refresh_token(new_refresh_token),
                        "previous_refresh_token_hash": old_hash,
                        "rotated_at": now,
                        "last_active": now,
                        "expires_at": now + timedelta(days=auth.REFRESH_TOKEN_EXPIRE_DAYS),
                    },
                    synchronize_session=False,
                )
            )
            commit_or_rollback(self.db)
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return updated == 1

    async def touch_within_grace(self, refresh_token: str) -> bool:
        now = datetime.now(UTC)
        token_hash = auth.hash_refresh_token(refresh_token)
        try:
            updated = (
                self.db.query(models.UserSession)
                .filter(*auth.grace_session_filters(token_hash, now), *auth.live_session_filters(now))
                .update({"last_active": now}, synchronize_session=False)
            )
            commit_or_rollback(self.db)
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return updated == 1

    async def revoke_stale_for_device(self, *, user_id: str, device_name: str) -> int:
        if not device_name:
            return 0
        now = datetime.now(UTC)
        try:
            revoked = (
                self.db.query(models.UserSession)
                .filter(
                    models.UserSession.user_id == user_id,
                    models.UserSession.device_name == device_name,
                    models.UserSession.is_active.is_(True),
                    models.UserSession.last_active < now - timedelta(days=auth.STALE_DEVICE_SESSION_DAYS),
                )
                .update({"is_active": False, "revoked_at": now}, synchronize_session=False)
            )
            commit_or_rollback(self.db)
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return revoked

    async def list_all_for_user(self, user_id: str) -> List[UserSession]:
        now = datetime.now(UTC)
        live = and_(*auth.live_session_filters(now))
        rows = (
            self.db.query(models.UserSession, live)
            .filter(models.UserSession.user_id == user_id)
            .order_by(models.UserSession.last_active.desc(), models.UserSession.id)
            .all()
        )
        return [replace(_to_domain(orm), is_active=bool(is_live)) for orm, is_live in rows]

    async def revoke_sessions(self, *, user_id: str, session_ids: List[str]) -> int:
        now = datetime.now(UTC)
        try:
            revoked = (
                self.db.query(models.UserSession)
                .filter(
                    models.UserSession.id.in_([UUID(str(sid)) for sid in session_ids]),
                    models.UserSession.user_id == user_id,
                    models.UserSession.is_active.is_(True),
                    models.UserSession.revoked_at.is_(None),
                )
                .update({"is_active": False, "revoked_at": now}, synchronize_session=False)
            )
            commit_or_rollback(self.db)
        except SQLAlchemyError:
            self.db.rollback()
            raise
        return revoked
