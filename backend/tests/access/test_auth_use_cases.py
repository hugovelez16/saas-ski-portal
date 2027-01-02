"""Pruebas unitarias de los casos de uso de autenticacion con dobles en memoria (#198)."""

import logging
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from audit import AuditAction
from src.access.application.use_cases.auth.activate_two_factor import ActivateTwoFactorUseCase
from src.access.application.use_cases.auth.confirm_password_reset import ConfirmPasswordResetUseCase
from src.access.application.use_cases.auth.dev_login import DevLoginUseCase
from src.access.application.use_cases.auth.dev_status import GetDevStatusUseCase
from src.access.application.use_cases.auth.disable_two_factor import DisableTwoFactorUseCase
from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.list_sessions import ListSessionsUseCase
from src.access.application.use_cases.auth.login import LoginUseCase
from src.access.application.use_cases.auth.logout import LogoutUseCase
from src.access.application.use_cases.auth.refresh_session import RefreshSessionUseCase
from src.access.application.use_cases.auth.request_password_reset import RequestPasswordResetUseCase
from src.access.application.use_cases.auth.revoke_session import RevokeSessionUseCase
from src.access.application.use_cases.auth.setup_two_factor import SetupTwoFactorUseCase
from src.access.application.use_cases.auth.verify_two_factor import VerifyTwoFactorUseCase
from src.access.domain.entities.user import User, UserRole
from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.auth_ports import (
    DevAuthPort,
    RefreshTokenPayload,
    ResetTokenPort,
    TokenBlacklistPort,
    TokenServicePort,
    TotpServicePort,
)
from src.access.domain.ports.security_ports import PasswordHasherPort, UserMailerPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.shared.domain.domain_exceptions import (
    AuthenticationException,
    BadRequestException,
    ConflictException,
    EntityNotFoundException,
    RateLimitExceededException,
    ServiceUnavailableException,
    UnauthorizedDomainActionException,
)

# Generadas en ejecucion: ninguna credencial de prueba va como literal (CLAUDE.md, regla 9).
SAMPLE_PASSWORD = secrets.token_urlsafe(12)
NEW_PASSWORD = secrets.token_urlsafe(12)
SAMPLE_TOTP_SECRET = secrets.token_urlsafe(12)


class _InMemoryUserRepo(UserRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.users: dict[str, User] = {}
        self.hashes: dict[str, str] = {}
        self.otp_secrets: dict[str, str | None] = {}
        self.must_change: dict[str, bool] = {}

    def seed(self, user: User, password_hash: str = "h", otp_secret: str | None = None) -> User:
        self.users[user.id] = user
        self.hashes[user.id] = password_hash
        self.otp_secrets[user.id] = otp_secret
        return user

    async def get_by_id(self, user_id: str, *, for_update: bool = False):
        return self.users.get(user_id)

    async def get_by_email(self, email: str):
        clean = email.strip().lower()
        return next((u for u in self.users.values() if u.email == clean), None)

    async def get_by_google_sub(self, subject: str):
        return next((u for u in self.users.values() if u.google_sub == subject), None)

    async def link_google_sub(self, user_id: str, subject: str, *, commit: bool = True) -> bool:
        user = self.users.get(user_id)
        if user is None:
            return False
        if any(u.google_sub == subject for u in self.users.values() if u.id != user_id):
            return False
        if user.google_sub is None:
            user.google_sub = subject
        return user.google_sub == subject

    async def list_users(self, skip: int = 0, limit: int = 100):
        return list(self.users.values())[skip : skip + limit]

    async def save(self, user: User):
        self.users[user.id] = user
        return user

    async def update_status(self, user_id: str, is_active: bool):
        user = self.users.get(user_id)
        if user:
            user.is_active = is_active
        return user

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        return sum(1 for u in self.users.values() if u.role == UserRole.ADMIN and u.is_active)

    async def add(
        self,
        *,
        email,
        first_name,
        last_name,
        hashed_password,
        must_change_password,
        has_password: bool = True,
        verified: bool = True,
        commit: bool = True,
    ):
        user = User(
            id="u-new",
            email=email,
            first_name=first_name or "",
            last_name=last_name or "",
            has_password=has_password,
            email_verified_at=datetime.now(UTC) if verified else None,
        )
        return self.seed(user, password_hash=hashed_password)

    async def mark_email_verified(self, user_id: str, verified_at: datetime, *, commit: bool = True) -> None:
        if user_id in self.users:
            self.users[user_id].email_verified_at = verified_at

    async def get_password_hash(self, user_id: str):
        return self.hashes.get(user_id)

    async def set_password(self, user_id: str, hashed_password: str, *, must_change_password: bool) -> None:
        self.hashes[user_id] = hashed_password
        self.must_change[user_id] = must_change_password
        if user_id in self.users:
            self.users[user_id].must_change_password = must_change_password
            self.users[user_id].has_password = True

    async def disable_two_factor(self, user_id: str) -> None:
        await self.clear_two_factor(user_id)

    async def get_otp_secret(self, user_id: str):
        return self.otp_secrets.get(user_id)

    async def set_two_factor_secret(self, user_id: str, encrypted_secret: str) -> None:
        self.otp_secrets[user_id] = encrypted_secret
        user = self.users[user_id]
        user.is_2fa_enabled = False
        user.has_otp_secret = True

    async def enable_two_factor(self, user_id: str) -> None:
        self.users[user_id].is_2fa_enabled = True

    async def clear_two_factor(self, user_id: str) -> None:
        self.otp_secrets[user_id] = None
        user = self.users[user_id]
        user.is_2fa_enabled = False
        user.has_otp_secret = False


class _InMemorySessionRepo(UserSessionRepositoryPort):
    def __init__(self):
        self.sessions: dict[str, UserSession] = {}
        self.by_token: dict[str, UserSession] = {}
        # Token anterior -> (sesion, instante de rotacion). Solo para la gracia de 60 s.
        self.grace: dict[str, tuple[UserSession, datetime]] = {}
        self.stale_calls: list[tuple[str, str | None]] = []
        self._seq = 0

    async def create(self, *, user_id: str, refresh_token: str, device_name: str | None, ip_address: str | None):
        self._seq += 1
        sid = f"sess-{self._seq}"
        session = UserSession(
            id=sid,
            user_id=user_id,
            device_name=device_name,
            ip_address=ip_address,
            is_active=True,
            last_active=datetime.now(UTC),
            created_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        self.sessions[sid] = session
        self.by_token[refresh_token] = session
        return session

    async def get_active_by_refresh_token(self, refresh_token: str):
        session = self.by_token.get(refresh_token)
        if session and session.is_active and session.revoked_at is None:
            return session
        return None

    async def revoke_by_refresh_token(self, refresh_token: str) -> bool:
        session = self.by_token.get(refresh_token)
        if not session or not session.is_active:
            return False
        session.is_active = False
        session.revoked_at = datetime.now(UTC)
        return True

    async def rotate(self, *, old_refresh_token, user_id, refresh_token, device_name, ip_address):
        raise NotImplementedError("rotate no se ejercita en los casos de autenticacion")

    async def list_active_for_user(self, user_id: str):
        return [s for s in self.sessions.values() if s.user_id == user_id and s.is_active and s.revoked_at is None]

    async def revoke_by_id_for_user(self, session_id: str, user_id: str) -> bool:
        session = self.sessions.get(session_id)
        if not session or session.user_id != user_id:
            return False
        session.is_active = False
        session.revoked_at = datetime.now(UTC)
        return True

    async def rotate_in_place(self, *, refresh_token: str, new_refresh_token: str) -> bool:
        # Solo el token vigente (presente en by_token) puede rotar; el anterior pasa a la gracia.
        session = self.by_token.get(refresh_token)
        if session is None or not session.is_active or session.revoked_at is not None:
            return False
        del self.by_token[refresh_token]
        self.by_token[new_refresh_token] = session
        self.grace[refresh_token] = (session, datetime.now(UTC))
        return True

    async def touch_within_grace(self, refresh_token: str) -> bool:
        entry = self.grace.get(refresh_token)
        if entry is None:
            return False
        session, rotated_at = entry
        if not session.is_active or session.revoked_at is not None:
            return False
        if datetime.now(UTC) - rotated_at >= timedelta(seconds=60):
            return False
        session.last_active = datetime.now(UTC)
        return True

    async def revoke_stale_for_device(self, *, user_id: str, device_name: str) -> int:
        self.stale_calls.append((user_id, device_name))
        if not device_name:
            return 0
        now = datetime.now(UTC)
        revoked = 0
        for session in self.sessions.values():
            if (
                session.user_id == user_id
                and session.device_name == device_name
                and session.is_active
                and session.last_active < now - timedelta(days=7)
            ):
                session.is_active = False
                session.revoked_at = now
                revoked += 1
        return revoked


class _InMemoryCompanyRepo(CompanyRepositoryPort):
    def __init__(self):
        self.companies: dict[str, Company] = {}

    async def get_by_id(self, company_id: str):
        return self.companies.get(company_id)

    async def get_by_name(self, name: str):
        return None

    async def list_companies(self, skip=0, limit=100, *, include_inactive=False):
        return []

    async def count_companies(self, *, include_inactive=False):
        return 0

    async def save(self, company: Company):
        self.companies[company.id] = company
        return company

    async def delete(self, company_id: str):
        return False

    async def count_dependencies(self, company_id: str):
        return {}

    async def count_work_logs_by_types(self, company_id: str, type_keys):
        return {}

    async def count_member_rates_by_types(self, company_id: str, type_keys):
        return {}

    async def remove_shift_types_from_rates(self, company_id: str, type_keys):
        return 0


class _FakeHasher(PasswordHasherPort):
    def hash(self, plain: str) -> str:
        return f"h:{plain}"

    def verify(self, plain: str, hashed: str) -> bool:
        return hashed == f"h:{plain}"


class _SpyHasher(_FakeHasher):
    """Registra cada llamada a verify como (plain, hashed) para comprobar que siempre se verifica."""

    def __init__(self):
        self.verify_calls: list[tuple[str, str]] = []

    def verify(self, plain: str, hashed: str) -> bool:
        self.verify_calls.append((plain, hashed))
        return super().verify(plain, hashed)


class _FakeTokenService(TokenServicePort):
    def __init__(self):
        self.refresh_payloads: dict[str, RefreshTokenPayload] = {}
        self.generated_calls: list[dict] = []
        # token -> (admin_id, target_id) de los tokens de suplantacion conocidos por el fake.
        self.impersonation_tokens: dict[str, tuple[str, str]] = {}

    def create_provisional_2fa_token(self, user_id: str, *, expires_minutes: int = 5) -> str:
        return f"prov:{user_id}:{expires_minutes}"

    def generate_user_tokens(
        self, user_id: str, *, company_id=None, scope=None, force_none=False, view_as=None
    ) -> tuple[str, str]:
        self.generated_calls.append(
            {
                "user_id": user_id,
                "company_id": company_id,
                "scope": scope,
                "force_none": force_none,
                "view_as": view_as,
            }
        )
        access = f"acc:{user_id}:{None if force_none else company_id}:{view_as}"
        refresh = f"ref:{secrets.token_urlsafe(8)}"
        self.refresh_payloads[refresh] = RefreshTokenPayload(
            user_id=user_id, scope=scope or "full", company_id=company_id, view_as=view_as
        )
        return access, refresh

    def decode_refresh_token(self, refresh_token: str):
        return self.refresh_payloads.get(refresh_token)

    def create_impersonation_tokens(
        self,
        *,
        target_user_id: str,
        admin_user_id: str,
        company_id=None,
        expires_at=None,
        resolve_company: bool = True,
    ) -> tuple[str, str, int]:
        return f"imp-acc:{target_user_id}", f"imp-ref:{target_user_id}", 600

    def extract_impersonation_ids(self, tokens):
        for token in tokens:
            if token in self.impersonation_tokens:
                return self.impersonation_tokens[token]
        return None

    def access_token_max_age_seconds(self) -> int:
        return 1800

    def refresh_token_max_age_seconds(self) -> int:
        return 2592000

    def extract_session_owner_id(self, access_token, refresh_token):
        return None


def _register_impersonation(tokens: _FakeTokenService, *, admin_id: str, target_id: str) -> tuple[str, str]:
    """Registra un par access/refresh de suplantacion en el fake y devuelve ambos tokens."""
    access, refresh = f"imp-acc:{target_id}", f"imp-ref:{target_id}"
    tokens.impersonation_tokens[access] = (admin_id, target_id)
    tokens.impersonation_tokens[refresh] = (admin_id, target_id)
    return access, refresh


class _FakeBlacklist(TokenBlacklistPort):
    def __init__(self):
        self.blacklisted: list[tuple[str, int]] = []

    def blacklist_access_token(self, token: str, *, min_ttl: int = 0) -> None:
        self.blacklisted.append((token, min_ttl))

    def is_blacklisted(self, token: str) -> bool:
        return any(t == token for t, _ in self.blacklisted)


class _FakeAuditLog(AuditLogPort):
    def __init__(self):
        self.records: list[dict] = []
        self.commits = 0

    async def record(self, **kwargs) -> None:
        self.records.append(kwargs)

    async def commit(self) -> None:
        self.commits += 1


class _FakeTotp(TotpServicePort):
    def __init__(self, valid_code: str = "123456", error: Exception | None = None):
        self.valid_code = valid_code
        self.error = error

    def generate_secret(self) -> str:
        return SAMPLE_TOTP_SECRET

    def encrypt_secret(self, secret: str) -> str:
        return f"enc:{secret}"

    def get_provisioning_uri(self, secret: str, email: str) -> str:
        return f"otpauth://totp/Vesotel:{email}?secret={secret}"

    def verify_protected(self, user_id: str, encrypted_secret: str, code: str) -> bool:
        if self.error is not None:
            raise self.error
        return code == self.valid_code


class _FakeResetTokens(ResetTokenPort):
    def __init__(self):
        self.tokens: dict[str, str] = {}
        self.consumed: list[str] = []
        self.released: list[str] = []
        self._claimed: dict[str, str] = {}

    def create_token(self, email: str) -> str:
        tok = f"rst:{secrets.token_urlsafe(8)}"
        self.tokens[tok] = email
        return tok

    def verify_token(self, token: str):
        return self.tokens.get(token)

    def consume_token(self, token: str) -> bool:
        self.consumed.append(token)
        email = self.tokens.pop(token, None)
        if email is None:
            return False
        self._claimed[token] = email
        return True

    def release_token(self, token: str) -> None:
        # Devuelve al estado verificable el token reclamado; sin efecto si no estaba reclamado.
        self.released.append(token)
        email = self._claimed.pop(token, None)
        if email is not None:
            self.tokens[token] = email


class _SingleClaimResetTokens(_FakeResetTokens):
    """Token que sigue siendo verificable, pero que solo se reclama una vez (simula el consumo atomico)."""

    def __init__(self, claim_results: list[bool]):
        super().__init__()
        self._claim_results = list(claim_results)
        self.claim_calls = 0

    def verify_token(self, token: str):
        return "a@vesotel.com"

    def consume_token(self, token: str) -> bool:
        self.claim_calls += 1
        return self._claim_results.pop(0)


class _FakeMailer(UserMailerPort):
    def __init__(self, fail: bool = False):
        self.sent: list[str] = []
        self.fail = fail

    async def send_welcome(self, email: str) -> None:
        pass

    async def send_password_reset(self, email: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.sent.append(email)

    async def send_password_setup(self, email: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.sent.append(email)


class _FakeDevAuth(DevAuthPort):
    def __init__(self, dev_mode: bool = False, admin_user: User | None = None):
        self._dev_mode = dev_mode
        self._admin = admin_user

    def is_dev_mode(self) -> bool:
        return self._dev_mode

    def dev_admin_email(self) -> str:
        return "admin@vesotel.com"

    def ensure_dev_admin_user(self) -> User:
        assert self._admin is not None
        return self._admin


async def test_issue_auth_session_revoca_obsoletas_del_mismo_dispositivo_al_emitir():
    # Seccion dispositivo obsoleto (7 dias): al emitir sesion se pide revocar las del mismo device_name.
    sessions = _InMemorySessionRepo()
    uc = IssueAuthSessionUseCase(sessions, _FakeTokenService())
    user = User(id="u1", email="a@vesotel.com", email_verified_at=datetime.now(UTC))

    await uc.execute(user=user, device_name="Firefox")

    assert sessions.stale_calls == [("u1", "Firefox")]


async def test_issue_auth_session_no_revoca_obsoletas_con_token_provisional_2fa():
    # Seccion dispositivo obsoleto: el token provisional 2FA no emite sesion, asi que no revoca nada.
    sessions = _InMemorySessionRepo()
    uc = IssueAuthSessionUseCase(sessions, _FakeTokenService())
    user = User(
        id="u1",
        email="a@vesotel.com",
        is_2fa_enabled=True,
        email_verified_at=datetime.now(UTC),
    )

    result = await uc.execute(user=user, device_name="Firefox")

    assert result.requires_2fa is True
    assert sessions.stale_calls == []


async def test_issue_auth_session_rejects_inactive_user():
    uc = IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService())
    user = User(id="u1", email="a@vesotel.com", is_active=False)

    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(user=user)


async def test_issue_auth_session_returns_provisional_2fa_without_session():
    sessions = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    uc = IssueAuthSessionUseCase(sessions, tokens)
    user = User(id="u1", email="a@vesotel.com", is_2fa_enabled=True, email_verified_at=datetime.now(UTC))

    result = await uc.execute(user=user)

    assert result.requires_2fa is True
    assert result.access_token == "prov:u1:5"
    assert result.refresh_token is None
    assert result.access_max_age == 300
    assert len(sessions.sessions) == 0


async def test_issue_auth_session_skip_2fa_issues_full_tokens_and_force_none_for_pa():
    sessions = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    uc = IssueAuthSessionUseCase(sessions, tokens)
    pa = User(id="pa1", email="pa@vesotel.com", role=UserRole.ADMIN, is_2fa_enabled=True)

    result = await uc.execute(user=pa, company_id="c1", device_name="ua", ip_address="127.0.0.1", skip_2fa=True)

    assert result.requires_2fa is False
    assert result.refresh_token is not None
    assert tokens.generated_calls[0]["force_none"] is True
    assert len(sessions.sessions) == 1


async def test_login_invalid_credentials_raises_authentication_error_with_bearer():
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash=f"h:{SAMPLE_PASSWORD}")
    uc = LoginUseCase(
        users,
        _FakeHasher(),
        _FakeDevAuth(dev_mode=False),
        IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService()),
    )

    with pytest.raises(AuthenticationException) as exc:
        await uc.execute(email="a@vesotel.com", password=NEW_PASSWORD)

    assert exc.value.www_authenticate == "Bearer"


async def test_login_dev_bypass_authenticates_dev_admin():
    dev_admin = User(id="pa1", email="admin@vesotel.com", role=UserRole.ADMIN)
    users = _InMemoryUserRepo()
    sessions = _InMemorySessionRepo()
    uc = LoginUseCase(
        users,
        _FakeHasher(),
        _FakeDevAuth(dev_mode=True, admin_user=dev_admin),
        IssueAuthSessionUseCase(sessions, _FakeTokenService()),
    )

    result = await uc.execute(email="admin@vesotel.com", password="ignored")

    assert result.requires_2fa is False
    assert len(sessions.sessions) == 1


async def test_verify_two_factor_blacklists_pending_token_and_issues_session():
    users = _InMemoryUserRepo()
    user = users.seed(
        User(
            id="u1",
            email="a@vesotel.com",
            is_2fa_enabled=True,
            has_otp_secret=True,
            email_verified_at=datetime.now(UTC),
        ),
        otp_secret="enc",
    )
    sessions = _InMemorySessionRepo()
    blacklist = _FakeBlacklist()
    uc = VerifyTwoFactorUseCase(users, _FakeTotp("654321"), blacklist, IssueAuthSessionUseCase(sessions, _FakeTokenService()))

    result = await uc.execute(
        user=user,
        token_scope="2fa_pending",
        code="654321",
        pending_token="pending-jwt",
        company_id="c1",
    )

    assert result.requires_2fa is False
    assert blacklist.blacklisted == [("pending-jwt", 1)]
    assert len(sessions.sessions) == 1


async def test_verify_two_factor_propagates_429_and_503_and_rejects_wrong_scope():
    users = _InMemoryUserRepo()
    user = users.seed(User(id="u1", email="a@vesotel.com", is_2fa_enabled=True), otp_secret="enc")
    issue = IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService())

    with pytest.raises(UnauthorizedDomainActionException):
        await VerifyTwoFactorUseCase(users, _FakeTotp(), _FakeBlacklist(), issue).execute(
            user=user, token_scope="full", code="123456"
        )

    with pytest.raises(RateLimitExceededException):
        await VerifyTwoFactorUseCase(users, _FakeTotp(error=RateLimitExceededException("limit")), _FakeBlacklist(), issue).execute(
            user=user, token_scope="2fa_pending", code="123456"
        )

    with pytest.raises(ServiceUnavailableException):
        await VerifyTwoFactorUseCase(users, _FakeTotp(error=ServiceUnavailableException("down")), _FakeBlacklist(), issue).execute(
            user=user, token_scope="2fa_pending", code="123456"
        )


async def test_refresh_session_pa_drops_missing_company_and_blocks_impersonated():
    users = _InMemoryUserRepo()
    users.seed(User(id="pa1", email="pa@vesotel.com", role=UserRole.ADMIN))
    sessions = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    companies = _InMemoryCompanyRepo()

    _, refresh = tokens.generate_user_tokens("pa1", company_id="missing-c", scope="full", view_as="worker")
    await sessions.create(user_id="pa1", refresh_token=refresh, device_name=None, ip_address=None)

    uc = RefreshSessionUseCase(users, sessions, companies, tokens)
    # R-ACC-38 (#777): el resultado trae access_token, refresh_token nuevo (rotado) y max_age.
    resultado = await uc.execute(refresh_token=refresh)

    assert resultado.access_max_age == 1800
    assert resultado.access_token == "acc:pa1:None:None"
    assert resultado.refresh_token is not None
    assert resultado.refresh_token != refresh

    _, imp_refresh = tokens.generate_user_tokens("pa1", scope="impersonated")
    await sessions.create(user_id="pa1", refresh_token=imp_refresh, device_name=None, ip_address=None)
    with pytest.raises(AuthenticationException):
        await uc.execute(refresh_token=imp_refresh)
    assert await sessions.get_active_by_refresh_token(imp_refresh) is None


async def test_logout_blacklists_access_and_revokes_session():
    # R-ACC-67: un token que no es de suplantacion no audita y entra en la lista negra con min_ttl 0.
    sessions = _InMemorySessionRepo()
    await sessions.create(user_id="u1", refresh_token="r1", device_name=None, ip_address=None)
    await sessions.create(user_id="u2", refresh_token="r-ajena", device_name=None, ip_address=None)
    blacklist = _FakeBlacklist()
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, blacklist, _FakeTokenService(), _InMemoryUserRepo(), audit).execute(
        access_token="a1", refresh_token="r1"
    )

    assert blacklist.blacklisted == [("a1", 0)]
    assert await sessions.get_active_by_refresh_token("r1") is None
    # La sesion de otro usuario no se toca al cerrar la del usuario actual.
    assert await sessions.get_active_by_refresh_token("r-ajena") is not None
    assert audit.records == []
    assert audit.commits == 0


async def test_logout_during_impersonation_also_invalidates_admin_backup_session():
    # R-ACC-52, R-ACC-67: el logout durante una suplantacion tambien invalida la sesion de respaldo del PA
    # (admin_access_token a lista negra con min_ttl 0 y admin_refresh_token revocado); la auditoria no cambia.
    sessions = _InMemorySessionRepo()
    users = _InMemoryUserRepo()
    users.seed(User(id="pa1", email="pa@vesotel.com"))
    tokens = _FakeTokenService()
    access, refresh = _register_impersonation(tokens, admin_id="pa1", target_id="u-target")
    await sessions.create(user_id="u-target", refresh_token=refresh, device_name=None, ip_address=None)
    admin_access, admin_refresh = "adm-acc", "adm-ref"
    await sessions.create(user_id="pa1", refresh_token=admin_refresh, device_name=None, ip_address=None)
    blacklist = _FakeBlacklist()
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, blacklist, tokens, users, audit).execute(
        access_token=access,
        refresh_token=refresh,
        admin_access_token=admin_access,
        admin_refresh_token=admin_refresh,
    )

    assert ("adm-acc", 0) in blacklist.blacklisted
    assert await sessions.get_active_by_refresh_token(admin_refresh) is None
    assert await sessions.get_active_by_refresh_token(refresh) is None
    assert len(audit.records) == 1
    assert audit.records[0]["action"] == AuditAction.IMPERSONATION_ENDED
    assert audit.commits == 1


async def test_logout_without_impersonation_invalidates_admin_backup_tokens():
    # R-ACC-52: las cookies de respaldo se invalidan aunque el logout no sea durante una suplantacion; sin
    # suplantacion no hay auditoria de fin.
    sessions = _InMemorySessionRepo()
    await sessions.create(user_id="u1", refresh_token="r1", device_name=None, ip_address=None)
    await sessions.create(user_id="pa1", refresh_token="adm-ref", device_name=None, ip_address=None)
    blacklist = _FakeBlacklist()
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, blacklist, _FakeTokenService(), _InMemoryUserRepo(), audit).execute(
        access_token="a1",
        refresh_token="r1",
        admin_access_token="adm-acc",
        admin_refresh_token="adm-ref",
    )

    assert sorted(blacklist.blacklisted) == [("a1", 0), ("adm-acc", 0)]
    assert await sessions.get_active_by_refresh_token("r1") is None
    assert await sessions.get_active_by_refresh_token("adm-ref") is None
    assert audit.records == []
    assert audit.commits == 0


async def test_logout_during_impersonation_audits_end_once_and_blacklists_with_refresh_lifetime():
    # R-ACC-67, R-AUD-01: el fin de la suplantacion se audita con commit, ambos tokens de suplantacion quedan en la
    # lista negra con min_ttl de la vida del refresh y el refresh se revoca.
    sessions = _InMemorySessionRepo()
    users = _InMemoryUserRepo()
    users.seed(User(id="pa1", email="pa@vesotel.com"))
    tokens = _FakeTokenService()
    access, refresh = _register_impersonation(tokens, admin_id="pa1", target_id="u-target")
    await sessions.create(user_id="u-target", refresh_token=refresh, device_name=None, ip_address=None)
    blacklist = _FakeBlacklist()
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, blacklist, tokens, users, audit).execute(access_token=access, refresh_token=refresh)

    assert len(audit.records) == 1
    assert audit.records[0]["action"] == AuditAction.IMPERSONATION_ENDED
    assert audit.records[0]["actor_id"] == "pa1"
    assert audit.records[0]["target_user_id"] == "u-target"
    assert audit.commits == 1
    lifetime = tokens.refresh_token_max_age_seconds()
    assert sorted(blacklist.blacklisted) == sorted([(access, lifetime), (refresh, lifetime)])
    assert await sessions.get_active_by_refresh_token(refresh) is None


async def test_logout_during_impersonation_with_unknown_admin_audits_with_null_actor():
    # R-ACC-67: si el administrador ya no existe, el fin de la suplantacion se audita con actor_id None.
    sessions = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    access, refresh = _register_impersonation(tokens, admin_id="pa-borrado", target_id="u-target")
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, _FakeBlacklist(), tokens, _InMemoryUserRepo(), audit).execute(
        access_token=access, refresh_token=refresh
    )

    assert len(audit.records) == 1
    assert audit.records[0]["action"] == AuditAction.IMPERSONATION_ENDED
    assert audit.records[0]["actor_id"] is None
    assert audit.records[0]["target_user_id"] == "u-target"


@pytest.mark.parametrize("listed", ["access", "refresh"])
async def test_logout_during_impersonation_already_blacklisted_does_not_audit_again(listed):
    # R-ACC-67: si alguno de los tokens de suplantacion ya esta en la lista negra, el fin ya se audito: no se repite.
    sessions = _InMemorySessionRepo()
    users = _InMemoryUserRepo()
    users.seed(User(id="pa1", email="pa@vesotel.com"))
    tokens = _FakeTokenService()
    access, refresh = _register_impersonation(tokens, admin_id="pa1", target_id="u-target")
    await sessions.create(user_id="u-target", refresh_token=refresh, device_name=None, ip_address=None)
    blacklist = _FakeBlacklist()
    blacklist.blacklist_access_token(
        access if listed == "access" else refresh, min_ttl=tokens.refresh_token_max_age_seconds()
    )
    audit = _FakeAuditLog()

    await LogoutUseCase(sessions, blacklist, tokens, users, audit).execute(access_token=access, refresh_token=refresh)

    assert audit.records == []
    assert audit.commits == 0
    assert await sessions.get_active_by_refresh_token(refresh) is None


async def test_two_factor_setup_activate_and_disable():
    users = _InMemoryUserRepo()
    user = users.seed(User(id="u1", email="a@vesotel.com", is_2fa_enabled=False))
    totp = _FakeTotp("111222")

    setup_res = await SetupTwoFactorUseCase(users, totp).execute(user=user)
    assert setup_res.secret == SAMPLE_TOTP_SECRET
    assert users.otp_secrets["u1"] == f"enc:{SAMPLE_TOTP_SECRET}"
    assert user.is_2fa_enabled is False

    await ActivateTwoFactorUseCase(users, totp).execute(user=user, code="111222")
    assert user.is_2fa_enabled is True

    with pytest.raises(ConflictException):
        await SetupTwoFactorUseCase(users, totp).execute(user=user)

    await DisableTwoFactorUseCase(users, totp).execute(user=user, code="111222")
    assert user.is_2fa_enabled is False
    assert users.otp_secrets["u1"] is None


async def test_list_and_revoke_sessions():
    sessions = _InMemorySessionRepo()
    s1 = await sessions.create(user_id="u1", refresh_token="r1", device_name="PC", ip_address="1.1.1.1")
    await sessions.create(user_id="u2", refresh_token="r2", device_name="Mac", ip_address="2.2.2.2")

    listed = await ListSessionsUseCase(sessions).execute(user_id="u1")
    assert [s.id for s in listed] == [s1.id]

    await RevokeSessionUseCase(sessions).execute(session_id=s1.id, user_id="u1")
    assert await ListSessionsUseCase(sessions).execute(user_id="u1") == []

    with pytest.raises(EntityNotFoundException):
        await RevokeSessionUseCase(sessions).execute(session_id="sess-2", user_id="u1")


async def test_password_reset_request_and_confirm():
    # Issue #240 (R-ACC-89): execute solo decide (no envia); el envio va en send_password_reset_email.
    from src.access.application.use_cases.auth.models import PasswordResetEmailTask

    users = _InMemoryUserRepo()
    user = users.seed(User(id="u1", email="a@vesotel.com", must_change_password=True), password_hash="old")
    reset_tokens = _FakeResetTokens()
    mailer = _FakeMailer()
    uc = RequestPasswordResetUseCase(users, mailer)

    assert await uc.execute(email="missing@vesotel.com") is None
    assert mailer.sent == []

    pending = await uc.execute(email="a@vesotel.com")
    assert pending == PasswordResetEmailTask(user_id="u1", email="a@vesotel.com")
    assert mailer.sent == []

    await uc.send_password_reset_email(pending)
    assert mailer.sent == ["a@vesotel.com"]
    token = reset_tokens.create_token("a@vesotel.com")

    await ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher()).execute(
        token=token, new_password=NEW_PASSWORD
    )
    assert users.hashes["u1"] == f"h:{NEW_PASSWORD}"
    assert user.must_change_password is False
    assert reset_tokens.consumed == [token]

    with pytest.raises(BadRequestException):
        await ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher()).execute(
            token=token, new_password=NEW_PASSWORD
        )


async def test_send_password_reset_email_failure_logs_only_user_id(caplog):
    # Issue #224 punto 1 y #240 (R-ACC-89): un fallo de envio no lanza y el log solo contiene el id de usuario.
    from src.access.application.use_cases.auth.models import PasswordResetEmailTask

    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    uc = RequestPasswordResetUseCase(users, _FakeMailer(fail=True))
    pending = await uc.execute(email="a@vesotel.com")
    assert isinstance(pending, PasswordResetEmailTask)

    with caplog.at_level(logging.WARNING):
        await uc.send_password_reset_email(pending)

    assert "u1" in caplog.text
    assert "a@vesotel.com" not in caplog.text


async def test_confirm_reset_valid_token_for_deleted_user_returns_uniform_bad_request():
    # Issue #240 (R-ACC-88): token valido de un usuario ya borrado responde igual que un token invalido (400, no 404).
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _FakeResetTokens()
    token = reset_tokens.create_token("borrado@vesotel.com")
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    with pytest.raises(BadRequestException) as exc_info:
        await uc.execute(token=token, new_password=NEW_PASSWORD)

    # #560: mensaje de recuperacion en espanol
    assert exc_info.value.message == "El enlace de recuperación no es válido o ha caducado."
    assert users.hashes == {"u1": "old"}


async def test_login_unknown_email_verifies_against_dummy_hash_once():
    # Issue #224 punto 2: con usuario inexistente se verifica igualmente una vez (tiempo uniforme).
    hasher = _SpyHasher()
    uc = LoginUseCase(
        _InMemoryUserRepo(),
        hasher,
        _FakeDevAuth(dev_mode=False),
        IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService()),
    )

    with pytest.raises(AuthenticationException):
        await uc.execute(email="nadie@vesotel.com", password=NEW_PASSWORD)

    assert len(hasher.verify_calls) == 1
    assert hasher.verify_calls[0][0] == NEW_PASSWORD


async def test_login_user_without_password_hash_verifies_once_and_rejects():
    # Issue #224 punto 2: un usuario sin hash de contrasena tambien pasa por verify (hash ficticio).
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="")
    hasher = _SpyHasher()
    uc = LoginUseCase(
        users,
        hasher,
        _FakeDevAuth(dev_mode=False),
        IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService()),
    )

    with pytest.raises(AuthenticationException):
        await uc.execute(email="a@vesotel.com", password=NEW_PASSWORD)

    assert len(hasher.verify_calls) == 1


async def test_confirm_reset_second_use_of_same_token_is_rejected_without_writing_password():
    # Issue #224 punto 3: el consumo es atomico; la segunda peticion con el mismo token no cambia la contrasena.
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _SingleClaimResetTokens(claim_results=[True, False])
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    await uc.execute(token="rst:mismo", new_password=NEW_PASSWORD)
    hash_after_first = users.hashes["u1"]
    assert hash_after_first == f"h:{NEW_PASSWORD}"

    with pytest.raises(BadRequestException):
        await uc.execute(token="rst:mismo", new_password=secrets.token_urlsafe(12))

    assert users.hashes["u1"] == hash_after_first
    assert reset_tokens.claim_calls == 2


async def test_confirm_reset_failed_claim_rejects_before_setting_password():
    # Issue #224 punto 3: si el token no se reclama, no se llega a set_password.
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _SingleClaimResetTokens(claim_results=[False])
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    with pytest.raises(BadRequestException):
        await uc.execute(token="rst:mismo", new_password=NEW_PASSWORD)

    assert users.hashes["u1"] == "old"
    assert "u1" not in users.must_change


class _FailOnceUserRepo(_InMemoryUserRepo):
    """Falla en la primera llamada a set_password (simula un error de base de datos) y luego funciona."""

    def __init__(self):
        super().__init__()
        self.set_password_calls = 0

    async def set_password(self, user_id: str, hashed_password: str, *, must_change_password: bool) -> None:
        self.set_password_calls += 1
        if self.set_password_calls == 1:
            raise RuntimeError("fallo de base de datos simulado")
        await super().set_password(user_id, hashed_password, must_change_password=must_change_password)


class _FailOnceHasher(_FakeHasher):
    """Falla en la primera llamada a hash (simula un error del hasher) y luego funciona."""

    def __init__(self):
        self.hash_calls = 0

    def hash(self, plain: str) -> str:
        self.hash_calls += 1
        if self.hash_calls == 1:
            raise RuntimeError("fallo de hasher simulado")
        return super().hash(plain)


async def test_confirm_reset_set_password_failure_releases_token_for_retry():
    # Issue #731 (R-ACC-88): si set_password falla tras consumir el token, el error original se propaga,
    # el token queda liberado para reintentar y, tras un uso exitoso, vuelve a quedar consumido.
    users = _FailOnceUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _FakeResetTokens()
    token = reset_tokens.create_token("a@vesotel.com")
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    with pytest.raises(RuntimeError, match="fallo de base de datos simulado"):
        await uc.execute(token=token, new_password=NEW_PASSWORD)

    assert reset_tokens.released == [token]
    assert users.hashes["u1"] == "old"

    # Reintento con el mismo token: no debe rechazarse por token consumido.
    await uc.execute(token=token, new_password=NEW_PASSWORD)
    assert users.hashes["u1"] == f"h:{NEW_PASSWORD}"

    # Tercer uso: el token ya esta consumido de forma definitiva.
    with pytest.raises(BadRequestException):
        await uc.execute(token=token, new_password=secrets.token_urlsafe(12))
    assert users.hashes["u1"] == f"h:{NEW_PASSWORD}"


async def test_confirm_reset_hasher_failure_releases_token_for_retry():
    # Issue #731: si el hasher falla tras consumir el token, se libera y se propaga el error original.
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _FakeResetTokens()
    token = reset_tokens.create_token("a@vesotel.com")
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FailOnceHasher())

    with pytest.raises(RuntimeError, match="fallo de hasher simulado"):
        await uc.execute(token=token, new_password=NEW_PASSWORD)

    assert reset_tokens.released == [token]
    assert users.hashes["u1"] == "old"

    # Reintento con el mismo token: funciona.
    await uc.execute(token=token, new_password=NEW_PASSWORD)
    assert users.hashes["u1"] == f"h:{NEW_PASSWORD}"

    with pytest.raises(BadRequestException):
        await uc.execute(token=token, new_password=secrets.token_urlsafe(12))


async def test_confirm_reset_failed_claim_does_not_release_token():
    # Issue #731: si el reclamo no se gana (otra peticion ya consumio el token), no hay nada que liberar.
    users = _InMemoryUserRepo()
    users.seed(User(id="u1", email="a@vesotel.com"), password_hash="old")
    reset_tokens = _SingleClaimResetTokens(claim_results=[False])
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    with pytest.raises(BadRequestException):
        await uc.execute(token="rst:mismo", new_password=NEW_PASSWORD)

    assert reset_tokens.released == []


async def test_dev_login_and_status():
    dev_admin = User(id="pa1", email="admin@vesotel.com", role=UserRole.ADMIN)
    issue = IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService())

    status_off = GetDevStatusUseCase(_FakeDevAuth(dev_mode=False)).execute()
    assert status_off.dev_bypass is False and status_off.email is None

    # #560: mensaje del acceso directo en espanol
    with pytest.raises(UnauthorizedDomainActionException) as dev_off:
        await DevLoginUseCase(_FakeDevAuth(dev_mode=False), issue).execute()
    assert dev_off.value.message == "El acceso directo solo está disponible en el entorno de desarrollo."

    status_on = GetDevStatusUseCase(_FakeDevAuth(dev_mode=True)).execute()
    assert status_on.dev_bypass is True and status_on.email == "admin@vesotel.com"

    tokens = await DevLoginUseCase(_FakeDevAuth(dev_mode=True, admin_user=dev_admin), issue).execute(ip_address="127.0.0.1")
    assert tokens.requires_2fa is False and tokens.refresh_token is not None


async def test_confirm_reset_marks_has_password_true_for_google_user():
    users = _InMemoryUserRepo()
    user = users.seed(User(id="u-google", email="google@vesotel.com", has_password=False), password_hash="random")
    reset_tokens = _FakeResetTokens()
    token = reset_tokens.create_token(user.email)
    uc = ConfirmPasswordResetUseCase(users, reset_tokens, _FakeHasher())

    await uc.execute(token=token, new_password=NEW_PASSWORD)

    assert users.hashes["u-google"] == f"h:{NEW_PASSWORD}"
    assert user.has_password is True
    assert user.must_change_password is False
    assert reset_tokens.consumed == [token]
    assert reset_tokens.verify_token(token) is None
