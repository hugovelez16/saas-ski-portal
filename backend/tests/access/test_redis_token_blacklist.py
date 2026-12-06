"""Lista negra de tokens en Redis y dueno de la sesion de respaldo del PA (#237, R-ACC-67, R-ACC-52)."""

import uuid
from datetime import timedelta

import auth
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt as jose_jwt
from src.access.infrastructure.security.auth_services import AuthTokenService, RedisTokenBlacklist

from tests.factories import make_token, make_user

MIN_TTL = 3600


def _impersonated_access(*, expires_delta: timedelta) -> str:
    """Access de suplantacion (admin_user_id = PA) con la caducidad indicada."""
    return auth.create_access_token(
        data={"sub": str(uuid.uuid4()), "scope": "impersonated", "admin_user_id": str(uuid.uuid4())},
        expires_delta=expires_delta,
    )


def _foreign_signed(claims: dict) -> str:
    """Token firmado con una clave RSA ajena a la del backend (firma invalida)."""
    foreign_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    foreign_pem = foreign_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return jose_jwt.encode(claims, foreign_pem, algorithm=auth.ALGORITHM)


# --- RedisTokenBlacklist ---


def test_expired_impersonated_access_token_is_blacklisted_with_min_ttl(fake_redis):
    """R-ACC-67: un access de suplantacion ya caducado se registra en la lista negra con TTL min_ttl."""
    token = _impersonated_access(expires_delta=timedelta(minutes=-5))
    blacklist = RedisTokenBlacklist()

    blacklist.blacklist_access_token(token, min_ttl=MIN_TTL)

    jti = auth.jwt.get_unverified_claims(token)["jti"]
    assert fake_redis.store.get(f"bl_{jti}") == "1"
    assert fake_redis.ttls[f"bl_{jti}"] == MIN_TTL
    assert blacklist.is_blacklisted(token) is True


def test_is_blacklisted_is_false_for_token_not_registered(fake_redis):
    """R-ACC-15: un token valido que no esta en la lista negra no se considera revocado."""
    token = auth.create_access_token(data={"sub": str(uuid.uuid4()), "scope": "full"})

    assert RedisTokenBlacklist().is_blacklisted(token) is False


def test_is_blacklisted_is_false_for_invalid_signature_even_if_jti_is_registered(fake_redis):
    """R-ACC-15: con firma invalida no hay lista negra que valga, aunque el jti aparezca en Redis."""
    jti = "forged-jti-registered"
    forged = _foreign_signed(
        {
            "sub": str(uuid.uuid4()),
            "scope": "impersonated",
            "admin_user_id": str(uuid.uuid4()),
            "jti": jti,
            "exp": 4102444800,
        }
    )
    fake_redis.store[f"bl_{jti}"] = "1"

    assert RedisTokenBlacklist().is_blacklisted(forged) is False


# --- AuthTokenService.extract_session_owner_id ---


def test_extract_session_owner_id_returns_common_subject_for_admin_pair(db):
    """R-ACC-52: access y refresh de respaldo validos del mismo PA devuelven su id."""
    pa = make_user(db, role="admin")
    access = make_token(pa)
    refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full"})

    assert AuthTokenService(db).extract_session_owner_id(access, refresh) == str(pa.id)


def test_extract_session_owner_id_is_none_when_subjects_differ(db):
    """R-ACC-52: un access y un refresh de usuarios distintos no forman un respaldo valido."""
    pa = make_user(db, role="admin")
    other = make_user(db)
    access = make_token(pa)
    refresh = auth.create_refresh_token({"sub": str(other.id), "scope": "full"})

    assert AuthTokenService(db).extract_session_owner_id(access, refresh) is None


def test_extract_session_owner_id_accepts_expired_access_but_rejects_expired_refresh(db):
    """R-ACC-52: el access puede estar caducado (solo se exige firma); el refresh caducado no vale."""
    pa = make_user(db, role="admin")
    expired_access = auth.create_access_token(data={"sub": str(pa.id), "scope": "full"}, expires_delta=timedelta(minutes=-5))
    fresh_refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full"})
    expired_refresh = jose_jwt.encode(
        {"sub": str(pa.id), "scope": "full", "type": "refresh", "exp": 1_000_000_000, "jti": "expired-refresh"},
        auth.PRIVATE_KEY,
        algorithm=auth.ALGORITHM,
    )
    service = AuthTokenService(db)

    assert service.extract_session_owner_id(expired_access, fresh_refresh) == str(pa.id)
    assert service.extract_session_owner_id(expired_access, expired_refresh) is None


@pytest.mark.parametrize(
    ("kind", "scope"),
    [
        ("access", "impersonated"),
        ("access", "2fa_pending"),
        ("refresh", "impersonated"),
        ("refresh", "2fa_pending"),
    ],
)
def test_extract_session_owner_id_rejects_impersonated_or_pending_scopes(db, kind, scope):
    """R-ACC-52, R-ACC-66: ningun token de suplantacion ni provisional 2FA puede servir de respaldo del PA."""
    pa = make_user(db, role="admin")
    claims = {"sub": str(pa.id), "scope": scope}
    if kind == "access":
        access = auth.create_access_token(data=claims)
        refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full"})
    else:
        access = make_token(pa)
        refresh = auth.create_refresh_token(claims)

    assert AuthTokenService(db).extract_session_owner_id(access, refresh) is None


def test_extract_session_owner_id_is_none_when_a_token_is_missing(db):
    """R-ACC-52: sin access o sin refresh no hay respaldo completo."""
    pa = make_user(db, role="admin")

    assert AuthTokenService(db).extract_session_owner_id(make_token(pa), None) is None
    assert AuthTokenService(db).extract_session_owner_id(None, None) is None
