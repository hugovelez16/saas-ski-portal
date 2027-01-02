"""Adaptadores de autenticacion sobre `auth.py`, `dev_seed.py` y Redis."""

import os
import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Optional
from uuid import UUID

import auth
import dev_seed
import models
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import (
    DevAuthPort,
    RefreshTokenPayload,
    ResetTokenPort,
    TokenBlacklistPort,
    TokenServicePort,
    TotpServicePort,
)
from src.access.infrastructure.user_mapper import SqlAlchemyUserMapper
from src.shared.domain.domain_exceptions import RateLimitExceededException, ServiceUnavailableException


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

    def create_impersonation_tokens(
        self,
        *,
        target_user_id: str,
        admin_user_id: str,
        company_id: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        resolve_company: bool = True,
    ) -> tuple[str, str, int]:
        active_cid = company_id
        if resolve_company:
            orm_user = self.db.query(models.User).filter(models.User.id == target_user_id).first()
            if orm_user is None:
                raise ValueError(f"User {target_user_id} not found for impersonation")
            active_cid = auth.resolve_active_company(self.db, orm_user, None)

        now = datetime.now(UTC)
        if expires_at is None:
            effective_exp = now + timedelta(minutes=10)
            max_age = 600
        else:
            effective_exp = expires_at
            max_age = max(int(expires_at.timestamp() - now.timestamp()), 1)

        access_data = {
            "sub": str(target_user_id),
            "scope": "impersonated",
            "admin_user_id": str(admin_user_id),
        }
        refresh_data = {
            "sub": str(target_user_id),
            "scope": "impersonated",
            "admin_user_id": str(admin_user_id),
        }
        if active_cid is not None:
            access_data["cid"] = str(active_cid)
            if not resolve_company:
                refresh_data["cid"] = str(active_cid)

        access_token = auth.create_access_token(data=access_data, expires_at=effective_exp)
        refresh_token = auth.create_refresh_token(data=refresh_data)
        return access_token, refresh_token, max_age

    def extract_impersonation_ids(self, tokens: Sequence[Optional[str]]) -> Optional[tuple[str, str]]:
        for token in tokens:
            if not token:
                continue
            try:
                payload = auth.jwt.decode(
                    token,
                    auth.PUBLIC_KEY,
                    algorithms=[auth.ALGORITHM],
                    options={"verify_exp": False},
                )
            except auth.JWTError:
                continue
            if payload.get("scope") != "impersonated":
                continue
            # Un token de suplantacion mas viejo que la vida del refresh no sirve para cerrar ni auditar (#242).
            iat = payload.get("iat")
            if not isinstance(iat, (int, float)) or iat < time.time() - self.refresh_token_max_age_seconds():
                continue
            admin_raw = payload.get("admin_user_id")
            target_raw = payload.get("sub")
            if not admin_raw or not target_raw:
                continue
            try:
                return str(UUID(str(admin_raw))), str(UUID(str(target_raw)))
            except (ValueError, TypeError):
                continue
        return None

    def access_token_max_age_seconds(self) -> int:
        return auth.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    def refresh_token_max_age_seconds(self) -> int:
        return auth.REFRESH_TOKEN_EXPIRE_DAYS * 86400

    def extract_session_owner_id(self, access_token: Optional[str], refresh_token: Optional[str]) -> Optional[str]:
        # La caducidad del access no se exige porque el refresh la renueva.
        if not access_token or not refresh_token:
            return None
        non_session_scopes = {"impersonated", "2fa_pending"}
        try:
            access_payload = auth.jwt.decode(
                access_token,
                auth.PUBLIC_KEY,
                algorithms=[auth.ALGORITHM],
                options={"verify_exp": False},
            )
            refresh_payload = auth.jwt.decode(refresh_token, auth.PUBLIC_KEY, algorithms=[auth.ALGORITHM])
        except auth.JWTError:
            return None
        if access_payload.get("type") != "access" or refresh_payload.get("type") != "refresh":
            return None
        if access_payload.get("scope") in non_session_scopes or refresh_payload.get("scope") in non_session_scopes:
            return None
        access_sub = access_payload.get("sub")
        refresh_sub = refresh_payload.get("sub")
        if not access_sub or not refresh_sub:
            return None
        if str(access_sub) != str(refresh_sub):
            return None
        return str(access_sub)


class RedisTokenBlacklist(TokenBlacklistPort):
    def blacklist_access_token(self, token: str, *, min_ttl: int = 0) -> None:
        if min_ttl <= 0:
            auth.blacklist_token(token)
            return
        try:
            payload = auth.jwt.decode(
                token,
                auth.PUBLIC_KEY,
                algorithms=[auth.ALGORITHM],
                options={"verify_exp": False},
            )
            jti = payload.get("jti")
            if jti:
                ttl = max(int(payload.get("exp", 0) - time.time()), min_ttl)
                auth.redis_manager.set(f"bl_{jti}", "1", ex=ttl)
        except auth.JWTError:
            pass

    def is_blacklisted(self, token: str) -> bool:
        try:
            payload = auth.jwt.decode(
                token,
                auth.PUBLIC_KEY,
                algorithms=[auth.ALGORITHM],
                options={"verify_exp": False},
            )
        except auth.JWTError:
            return False
        jti = payload.get("jti")
        if not jti:
            return False
        return bool(auth.redis_manager.get(f"bl_{jti}"))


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

    def release_token(self, token: str) -> None:
        auth.release_reset_token(token)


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
