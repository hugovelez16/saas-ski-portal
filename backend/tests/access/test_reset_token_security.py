"""
Pruebas unitarias de seguridad para tokens de reseteo de contrasena y proteccion contra replay attacks.
"""

import auth
import redis_config

from tests.fakes import FakeRedisClient


def test_reset_token_creation_and_single_use_revocation():
    email = "usuario.seguro@vesotel.com"
    token = auth.create_reset_token(email)

    # 1. Primera verificacion debe ser valida
    verified_email = auth.verify_reset_token(token)
    assert verified_email == email

    # 2. Consumo del token
    consumed = auth.consume_reset_token(token)
    assert consumed is True

    # 3. Segunda verificacion debe fallar (replay attack prevenido)
    replayed_email = auth.verify_reset_token(token)
    assert replayed_email is None


def test_invalid_or_tampered_reset_token():
    assert auth.verify_reset_token("token_invalido_totalmente") is None


def test_consume_reset_token_second_use_returns_false(fake_redis):
    # Issue #224 punto 3: el consumo es atomico; el mismo token solo se consume una vez.
    token = auth.create_reset_token("usuario.seguro@vesotel.com")

    assert auth.consume_reset_token(token) is True
    assert auth.consume_reset_token(token) is False


def test_consume_reset_token_stores_jti_in_redis(fake_redis):
    # Issue #224 punto 3: el consumo queda registrado en Redis, no solo en memoria del proceso.
    token = auth.create_reset_token("usuario.seguro@vesotel.com")
    jti = auth.jwt.get_unverified_claims(token)["jti"]

    assert auth.consume_reset_token(token) is True

    assert any(jti in key for key in fake_redis.store)


def test_consume_reset_token_fails_closed_when_redis_is_down(fake_redis):
    # Issue #224 punto 3: con Redis caido no se puede confirmar el consumo; devuelve False.
    redis_config.redis_manager._client = FakeRedisClient(raise_errors=True)
    token = auth.create_reset_token("usuario.seguro@vesotel.com")

    assert auth.consume_reset_token(token) is False
