"""Pruebas HTTP del anti-abuso del registro publico (issue #201): limite por correo, Redis caido y dominios desechables."""

import hashlib
import re
import secrets
from pathlib import Path

import email_utils
import models
import redis_config

from tests.factories import make_user
from tests.fakes import FakeRedisClient

REGISTER_URL = "/v2/auth/register"
RESEND_URL = "/v2/auth/resend-verification"
REPO_BACKEND_DIR = Path(__file__).resolve().parents[3]
DISPOSABLE_WORDS = ("mailinator", "desechable", "disposable", "lista")


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _hex() -> str:
    return secrets.token_hex(4)


def _patch_verification_mailer(monkeypatch, *, fail: bool = False) -> list[dict]:
    sent: list[dict] = []

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        if fail:
            raise RuntimeError(f"smtp down for {email} token={token}")
        sent.append({"email": email, "first_name": first_name, "token": token})

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)
    return sent


REGISTER_COMPANY_NAME = "Empresa de Ana Lopez"


def _tokens_for(db, emails: list[str]) -> int:
    """Tokens de verificacion de los correos dados (no globales: otros workers de xdist confirman los suyos)."""
    return (
        db.query(models.EmailVerificationToken)
        .join(models.User, models.User.id == models.EmailVerificationToken.user_id)
        .filter(models.User.email.in_(emails))
        .count()
    )


def _register(client, email: str):
    return client.post(
        REGISTER_URL,
        json={"email": email, "password": _pw(), "first_name": "Ana", "last_name": "Lopez"},
    )


def _resend(client, email: str):
    return client.post(RESEND_URL, json={"email": email})


def _assert_rate_limited(resp) -> None:
    """R-ACC-90: 429 con Retry-After entero entre 1 y la ventana de 3600 s."""
    assert resp.status_code == 429, resp.text
    retry_after = resp.headers.get("Retry-After")
    assert retry_after is not None, "falta la cabecera Retry-After"
    assert retry_after.isdigit() and 0 < int(retry_after) <= 3600, retry_after


def _assert_disposable_rejection(resp) -> None:
    """R-ACC-92: 422 con mensaje generico que no revela el dominio ni la lista."""
    assert resp.status_code == 422, resp.text
    # El 422 devuelve el correo enviado en `input`; lo que no puede revelar nada es el mensaje.
    messages = " ".join(str(err.get("msg", "")) for err in resp.json()["detail"]).lower()
    assert messages
    for word in DISPOSABLE_WORDS:
        assert word not in messages, f"el mensaje revela '{word}'"


def test_register_fourth_attempt_with_same_email_is_rate_limited(client, db, monkeypatch):
    """R-ACC-90: 3 altas con el mismo correo (distintas mayusculas) pasan; la 4a da 429 con Retry-After."""
    _patch_verification_mailer(monkeypatch)
    local = f"abuse_{_hex()}"

    for email in (f"{local}@vesotel.com", f"{local.upper()}@VESOTEL.com", f"{local.title()}@Vesotel.COM"):
        assert _register(client, email).status_code == 202

    _assert_rate_limited(_register(client, f"{local.upper()}@vesotel.com"))


def test_register_rate_limit_is_identical_for_existing_and_new_email(client, db, monkeypatch):
    """R-ACC-90, R-ACC-84: el limite cuenta igual exista o no el correo; el 429 es identico."""
    _patch_verification_mailer(monkeypatch)
    existing = make_user(db, email=f"exists_{_hex()}@vesotel.com", password=_pw())
    fresh_email = f"fresh_{_hex()}@vesotel.com"

    for _ in range(3):
        assert _register(client, existing.email).status_code == 202
        assert _register(client, fresh_email).status_code == 202

    blocked_existing = _register(client, existing.email)
    blocked_fresh = _register(client, fresh_email)

    _assert_rate_limited(blocked_existing)
    _assert_rate_limited(blocked_fresh)
    assert blocked_existing.json() == blocked_fresh.json()


def test_resend_third_attempt_passes_and_fourth_is_rate_limited(client, db, monkeypatch):
    """R-ACC-90: resend-verification admite 3 peticiones por correo en la hora y la 4a da 429."""
    _patch_verification_mailer(monkeypatch)
    email = f"resend_limit_{_hex()}@vesotel.com"
    assert _register(client, email).status_code == 202

    for _ in range(3):
        assert _resend(client, email).status_code == 202

    _assert_rate_limited(_resend(client, email.upper()))


def test_resend_rate_limit_applies_to_unknown_email_too(client, db, monkeypatch):
    """R-ACC-90, R-ACC-86: el limite de resend cuenta tambien correos inexistentes (respuesta uniforme)."""
    _patch_verification_mailer(monkeypatch)
    unknown = f"unknown_{_hex()}@vesotel.com"

    for _ in range(3):
        assert _resend(client, unknown).status_code == 202

    _assert_rate_limited(_resend(client, unknown))


def test_register_counter_does_not_consume_resend_counter(client, db, monkeypatch):
    """R-ACC-90: los contadores de register y resend son independientes."""
    _patch_verification_mailer(monkeypatch)
    email = f"separate_{_hex()}@vesotel.com"

    for _ in range(3):
        assert _register(client, email).status_code == 202
    _assert_rate_limited(_register(client, email))

    assert _resend(client, email).status_code == 202


def test_register_returns_503_and_creates_nothing_when_redis_is_down(client, db, monkeypatch):
    """R-ACC-91: Redis caido -> 503 en register sin usuario, empresa, token ni correo."""
    sent = _patch_verification_mailer(monkeypatch)
    email = f"redis_down_{_hex()}@vesotel.com"
    redis_config.redis_manager._client = FakeRedisClient(raise_errors=True)

    resp = _register(client, email)

    assert resp.status_code == 503, resp.text
    # Aserciones acotadas a esta alta: con `pytest -n auto` sobre PostgreSQL otros workers confirman filas propias.
    assert db.query(models.User).filter(models.User.email == email).count() == 0
    assert db.query(models.Company).filter(models.Company.name == REGISTER_COMPANY_NAME).count() == 0
    assert _tokens_for(db, [email]) == 0
    assert sent == []


def test_resend_returns_503_and_creates_no_token_when_redis_is_down(client, db, monkeypatch):
    """R-ACC-91: Redis caido -> 503 en resend sin tokens nuevos ni correo enviado."""
    sent = _patch_verification_mailer(monkeypatch)
    email = f"resend_down_{_hex()}@vesotel.com"
    assert _register(client, email).status_code == 202
    tokens_before = db.query(models.EmailVerificationToken).count()
    sent_before = len(sent)
    redis_config.redis_manager._client = FakeRedisClient(raise_errors=True)

    resp = _resend(client, email)

    assert resp.status_code == 503, resp.text
    assert db.query(models.EmailVerificationToken).count() == tokens_before
    assert len(sent) == sent_before


def test_register_rejects_disposable_domains_with_generic_422(client, db, monkeypatch, fake_redis):
    """R-ACC-92: dominio desechable (exacto, en mayusculas o subdominio) -> 422 sin crear nada ni contar en Redis."""
    sent = _patch_verification_mailer(monkeypatch)
    local = f"abuse_{_hex()}"
    candidates = (f"{local}@mailinator.com", f"{local.upper()}@MAILINATOR.COM", f"{local}@sub.mailinator.com")

    for email in candidates:
        _assert_disposable_rejection(_register(client, email))

    lowered = [email.lower() for email in candidates]
    assert db.query(models.User).filter(models.User.email.in_(lowered)).count() == 0
    assert db.query(models.Company).filter(models.Company.name == REGISTER_COMPANY_NAME).count() == 0
    assert _tokens_for(db, lowered) == 0
    assert sent == []
    # Las claves abuse:alert:* (#470) pueden existir; el rechazo no debe tocar los contadores de registro ni reenvio.
    assert not any(key.startswith(("abuse:register:", "abuse:resend:")) for key in fake_redis.store)


def test_register_accepts_company_domain_and_lookalike_domain(client, db, monkeypatch):
    """R-ACC-92: dominio normal y dominio parecido no listado no se rechazan."""
    _patch_verification_mailer(monkeypatch)
    local = f"ok_{_hex()}"

    assert _register(client, f"{local}@vesotel.com").status_code == 202
    assert _register(client, f"{local}@notmailinator.com").status_code == 202


def test_resend_rejects_disposable_domain_with_generic_422(client, db, monkeypatch, fake_redis):
    """R-ACC-92: resend con dominio desechable -> 422 generico sin tokens ni claves abuse:* en Redis."""
    sent = _patch_verification_mailer(monkeypatch)
    email = f"resend_disp_{_hex()}@mailinator.com"

    _assert_disposable_rejection(_resend(client, email))

    assert _tokens_for(db, [email]) == 0
    assert sent == []
    # Las claves abuse:alert:* (#470) pueden existir; el rechazo no debe tocar los contadores de registro ni reenvio.
    assert not any(key.startswith(("abuse:register:", "abuse:resend:")) for key in fake_redis.store)


def test_disposable_domain_list_file_contains_required_domains():
    """R-ACC-92: backend/data/disposable_domains.txt incluye los dominios minimos, con comentarios permitidos."""
    lines = (REPO_BACKEND_DIR / "data" / "disposable_domains.txt").read_text(encoding="utf-8").splitlines()
    domains = {line.strip().lower() for line in lines if line.strip() and not line.strip().startswith("#")}

    for required in (
        "mailinator.com",
        "yopmail.com",
        "guerrillamail.com",
        "10minutemail.com",
        "trashmail.com",
        "tempmail.com",
    ):
        assert required in domains, f"falta {required}"


def test_is_disposable_email_matches_exact_domain_and_parent_domains():
    """R-ACC-92: coincide el dominio exacto o un dominio padre, sin distinguir mayusculas."""
    from disposable_domains import is_disposable_email

    assert is_disposable_email("a@mailinator.com") is True
    assert is_disposable_email("A@MAILINATOR.COM") is True
    assert is_disposable_email("a@sub.mailinator.com") is True
    assert is_disposable_email("a@vesotel.com") is False
    assert is_disposable_email("a@notmailinator.com") is False


def test_email_limit_constants_match_design():
    """R-ACC-90: maximo 3 intentos por correo y ventana de 3600 segundos."""
    from src.access.application.use_cases.auth import abuse_limits

    assert abuse_limits.EMAIL_LIMIT == 3
    assert abuse_limits.EMAIL_WINDOW_SECONDS == 3600


def test_email_limit_key_hashes_email_and_separates_actions():
    """R-ACC-90, R-ACC-84: la clave (SHA-256) no contiene el correo en claro, es estable y separa register de resend."""
    from src.access.application.use_cases.auth.abuse_limits import email_limit_key

    local = f"abuse_{_hex()}"
    email = f"{local}@vesotel.com"
    key = email_limit_key("register", email)

    assert key == email_limit_key("register", email)
    assert key.startswith("abuse:register:email:")
    assert email not in key
    assert local not in key
    assert key != email_limit_key("resend", email)
    assert key != email_limit_key("register", f"other_{_hex()}@vesotel.com")
    digest = key.rsplit(":", 1)[1]
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest == hashlib.sha256(email.encode("utf-8")).hexdigest()
