"""Adaptadores de autenticacion sobre `auth.py`, `dev_seed.py` y Redis."""

import os
import time
from datetime import timedelta
from types import SimpleNamespace
from typing import Optional

import auth
import dev_seed
import models
from domain.entities.user import User
from domain.exceptions.domain_exceptions import RateLimitExceededException, ServiceUnavailableException
from domain.ports.auth_ports import (
    DevAuthPort,
    RefreshTokenPayload,
    ResetTokenPort,
    TokenBlacklistPort,
    TokenServicePort,
    TotpServicePort,
)
from fastapi import HTTPException
from infrastructure.persistence.sqlalchemy.mappers.user_mapper import SqlAlchemyUserMapper
from sqlalchemy.orm import Session


class AuthTokenService(TokenServicePort):
    def __init__(self, db: Session):
        self.db = db

    def create_provisional_2fa_token(self, user_id: str, *, expires_minutes: int = 5) -> str:
        return auth.create_access_token(
            data={"sub": str(user_id), "scope": "2fa_pending"},
            expires_delta=timedelta(minutes=expires_minutes),
        )

    def generate_user_tokens(
        self,
        user_id: str,
        *,
        company_id: Optional[str] = None,
        scope: Optional[str] = None,
        force_none: bool = False,
        view_as: Optional[str] = None,
    ) -> tuple[str, str]:
        orm_user = self.db.query(models.User).filter(models.User.id == user_id).first()
        if orm_user is None:
            raise ValueError(f"User {user_id} not found for token generation")
        return auth.generate_user_tokens(
            self.db,
            orm_user,
            company_id=company_id,
            scope=scope,
            force_none=force_none,
            view_as=view_as,
        )

    def decode_refresh_token(self, refresh_token: str) -> Optional[RefreshTokenPayload]:
        try:
            payload = auth.jwt.decode(refresh_token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
            if payload.get("type") != "refresh":
                return None
            user_id = payload.get("sub")
            if not user_id:
                return None
            return RefreshTokenPayload(
                user_id=str(user_id),
                scope=payload.get("scope"),
                company_id=payload.get("cid"),
                view_as=payload.get("view_as"),
            )
        except auth.JWTError:
            return None

    def access_token_max_age_seconds(self) -> int:
        return auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    def refresh_token_max_age_seconds(self) -> int:
        return auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400


class RedisTokenBlacklist(TokenBlacklistPort):
    def blacklist_access_token(self, token: str, *, min_ttl: int = 0) -> None:
        if min_ttl <= 0:
            auth.blacklist_token(token)
            return
        try:
            payload = auth.jwt.decode(token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
            jti = payload.get("jti")
            if jti:
                ttl = max(int(payload.get("exp", 0) - time.time()), min_ttl)
                auth.redis_manager.set(f"bl_{jti}", "1", ex=ttl)
        except auth.JWTError:
            pass


class AuthTotpService(TotpServicePort):
    def generate_secret(self) -> str:
        return auth.generate_totp_secret()

    def encrypt_secret(self, secret: str) -> str:
        return auth.encrypt_secret(secret)

    def get_provisioning_uri(self, secret: str, email: str) -> str:
        return auth.get_totp_uri(secret, email)

    def verify_protected(self, user_id: str, encrypted_secret: str, code: str) -> bool:
        user_proxy = SimpleNamespace(id=user_id, otp_secret=encrypted_secret)
        try:
            return auth.verify_totp_with_protection(user_proxy, code)
        except HTTPException as exc:
            if exc.status_code == 429:
                raise RateLimitExceededException(str(exc.detail)) from exc
            if exc.status_code == 503:
                raise ServiceUnavailableException(str(exc.detail)) from exc
            raise


class AuthResetTokenService(ResetTokenPort):
    def create_token(self, email: str) -> str:
        return auth.create_reset_token(email)

    def verify_token(self, token: str) -> Optional[str]:
        return auth.verify_reset_token(token)

    def consume_token(self, token: str) -> bool:
        return auth.consume_reset_token(token)


class DevSeedAuthAdapter(DevAuthPort):
    def __init__(self, db: Session):
        self.db = db

    def is_dev_mode(self) -> bool:
        return dev_seed.is_dev_mode()

    def dev_admin_email(self) -> str:
        return os.getenv("DEV_ADMIN_EMAIL", "admin@vesotel.com").strip().lower()

    def ensure_dev_admin_user(self) -> User:
        orm_user = dev_seed.ensure_dev_admin_user(self.db)
        return SqlAlchemyUserMapper.to_domain(orm_user)
