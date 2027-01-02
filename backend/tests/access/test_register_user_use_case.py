"""Pruebas unitarias de alta publica, verificacion de email y bloqueo de sesion sin verificar (#200)."""

import logging
import secrets
from datetime import UTC, datetime, timedelta

import contracts
import pytest
from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.models import VerificationEmailTask
from src.access.application.use_cases.auth.register_user import RegisterUserUseCase
from src.access.application.use_cases.auth.resend_verification import ResendVerificationUseCase
from src.access.application.use_cases.auth.verify_email import MSG_INVALID_VERIFICATION_TOKEN, VerifyEmailUseCase
from src.access.domain.entities.email_verification import EmailVerificationToken, hash_verification_token
from src.access.domain.entities.user import User, UserRole
from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.auth_ports import EmailVerificationMailerPort, TokenServicePort
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import (
    BadRequestException,
    ConflictException,
    UnauthorizedDomainActionException,
)


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


class _InMemoryUserRepo(UserRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.users: dict[str, User] = {}
        self.hashes: dict[str, str] = {}
        self._seq = 0

    def seed(self, user: User, password_hash: str = "h") -> User:
        self.users[user.id] = user
        self.hashes[user.id] = password_hash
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
        return None

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        return 0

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
        clean = email.strip().lower()
        if any(u.email == clean for u in self.users.values()):
            raise ConflictException("Email already registered")
        self._seq += 1
        user = User(
            id=f"u-{self._seq}",
            email=clean,
            first_name=first_name or "",
            last_name=last_name or "",
            role=UserRole.USER,
            is_active=True,
            must_change_password=must_change_password,
            has_password=has_password,
            email_verified_at=datetime.now(UTC) if verified else None,
        )
        return self.seed(user, password_hash=hashed_password)

    async def mark_email_verified(self, user_id: str, verified_at: datetime, *, commit: bool = True) -> None:
        if user_id in self.users:
            self.users[user_id].email_verified_at = verified_at

    async def get_password_hash(self, user_id: str):
        return self.hashes.get(user_id)

    async def set_password(
        self,
        user_id: str,
        hashed_password: str,
        *,
        must_change_password: bool,
        keep_refresh_token_hash: str | None = None,
    ) -> None:
        return None

    async def disable_two_factor(self, user_id: str) -> None:
        return None

    async def get_otp_secret(self, user_id: str):
        return None

    async def set_two_factor_secret(self, user_id: str, encrypted_secret: str) -> None:
        return None

    async def enable_two_factor(self, user_id: str) -> None:
        return None

    async def clear_two_factor(self, user_id: str) -> None:
        return None


class _InMemoryCompanyRepo(CompanyRepositoryPort):
    def __init__(self, *, fail_on_save: bool = False):
        self.companies: dict[str, Company] = {}
        self.fail_on_save = fail_on_save

    async def get_by_id(self, company_id: str):
        return self.companies.get(company_id)

    async def get_by_name(self, name: str):
        return None

    async def list_companies(self, skip=0, limit=100, *, include_inactive=False):
        return []

    async def count_companies(self, *, include_inactive=False):
        return 0

    async def save(self, company: Company, *, commit: bool = True):
        if self.fail_on_save:
            raise RuntimeError("db error saving company")
        self.companies[company.id] = company
        return company

    async def delete(self, company_id: str):
        return None

    async def count_dependencies(self, company_id: str):
        return {}

    async def count_work_logs_by_types(self, company_id: str, type_keys):
        return {}

    async def count_member_rates_by_types(self, company_id: str, type_keys):
        return {}

    async def remove_shift_types_from_rates(self, company_id: str, type_keys):
        return None


class _InMemoryMemberRepo(CompanyMemberRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.members: list[CompanyMember] = []

    async def get_membership(self, user_id: str, company_id: str, *, for_update: bool = False):
        return None

    async def get_active_membership(self, user_id: str, company_id: str):
        return None

    async def list_members_by_company(self, company_id: str, is_active=None):
        return []

    async def list_companies_by_user(self, user_id: str, is_active=None):
        return [m for m in self.members if m.user_id == user_id]

    async def list_manager_company_ids(self, user_id: str):
        return set()

    async def save(self, member: CompanyMember, *, commit: bool = True):
        self.members.append(member)
        return member

    async def delete(self, user_id: str, company_id: str):
        return None

    async def reorder(self, company_id: str, user_ids):
        return None

    async def count_work_logs(self, user_id: str, company_id: str):
        return 0


class _InMemoryVerificationRepo(EmailVerificationRepositoryPort):
    def __init__(self):
        self.tokens: dict[str, EmailVerificationToken] = {}
        self.invalidate_calls: list[str] = []
        self.hash_lookups: list[str] = []
        self.commits = 0
        self.rollbacks = 0

    async def create_token(self, token: EmailVerificationToken, *, commit: bool = True) -> EmailVerificationToken:
        self.tokens[token.token_hash] = token
        return token

    async def get_by_token_hash(self, token_hash: str, *, for_update: bool = False):
        self.hash_lookups.append(token_hash)
        return self.tokens.get(token_hash)

    async def invalidate_active_for_user(self, user_id: str, *, used_at: datetime, commit: bool = True) -> None:
        self.invalidate_calls.append(user_id)
        for tok in self.tokens.values():
            if tok.user_id == user_id and tok.used_at is None:
                tok.used_at = used_at

    async def mark_used(self, token_id: str, *, used_at: datetime, commit: bool = True) -> None:
        for tok in self.tokens.values():
            if tok.id == token_id:
                tok.used_at = used_at

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class _InMemoryAuditLog(AuditLogPort):
    def __init__(self):
        self.entries: list[dict] = []

    async def record(self, **kwargs) -> None:
        self.entries.append(kwargs)

    async def commit(self) -> None:
        return None


class _FakeHasher(PasswordHasherPort):
    def __init__(self):
        self.hash_calls = 0

    def hash(self, plain: str) -> str:
        self.hash_calls += 1
        return f"hashed:{plain}"

    def verify(self, plain: str, hashed: str) -> bool:
        return hashed == f"hashed:{plain}"


class _FakeMailer(EmailVerificationMailerPort):
    def __init__(self, *, fail: bool = False):
        self.sent: list[dict] = []
        self.fail = fail

    async def send_verification(self, *, email: str, first_name: str, token: str) -> None:
        if self.fail:
            raise RuntimeError(f"smtp down for {email} token={token}")
        self.sent.append({"email": email, "first_name": first_name, "token": token})


class _FakeRateLimiter(RateLimiterPort):
    def __init__(self):
        self.calls: list[dict] = []

    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        self.calls.append({"key": key, "limit": limit, "window_seconds": window_seconds})


class _InMemorySessionRepo(UserSessionRepositoryPort):
    def __init__(self):
        self.sessions: list[UserSession] = []

    async def create(self, *, user_id: str, refresh_token: str, device_name: str | None, ip_address: str | None):
        session = UserSession(
            id=f"s-{len(self.sessions) + 1}",
            user_id=user_id,
            device_name=device_name,
            ip_address=ip_address,
            is_active=True,
            last_active=datetime.now(UTC),
            created_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        self.sessions.append(session)
        return session

    async def get_active_by_refresh_token(self, refresh_token: str):
        return None

    async def revoke_by_refresh_token(self, refresh_token: str) -> bool:
        return False

    async def rotate(self, *, old_refresh_token, user_id, refresh_token, device_name, ip_address):
        raise NotImplementedError("rotate no se ejercita en el registro")

    async def rotate_in_place(self, *, refresh_token: str, new_refresh_token: str) -> bool:
        return False

    async def touch_within_grace(self, refresh_token: str) -> bool:
        return False

    async def revoke_stale_for_device(self, *, user_id: str, device_name: str) -> int:
        return 0

    async def list_active_for_user(self, user_id: str):
        return []

    async def revoke_by_id_for_user(self, session_id: str, user_id: str) -> bool:
        return False


class _FakeTokenService(TokenServicePort):
    def create_provisional_2fa_token(self, user_id: str, *, expires_minutes: int = 5) -> str:
        return f"prov:{user_id}"

    def generate_user_tokens(self, user_id: str, *, company_id=None, scope=None, force_none=False, view_as=None):
        return f"acc:{user_id}", f"ref:{secrets.token_urlsafe(8)}"

    def decode_refresh_token(self, refresh_token: str):
        return None

    def create_impersonation_tokens(self, **kwargs):
        return "a", "r", 600

    def extract_impersonation_ids(self, tokens):
        return None

    def access_token_max_age_seconds(self) -> int:
        return 1800

    def refresh_token_max_age_seconds(self) -> int:
        return 2592000

    def extract_session_owner_id(self, access_token, refresh_token):
        return None


async def test_register_user_creates_unverified_user_autonomous_company_worker_and_token():
    """R-ACC-11, R-ACC-75, R-ACC-76, R-ACC-77, R-ACC-84, R-AUD-29, R-EMP-40: alta publica completa."""
    users = _InMemoryUserRepo()
    companies = _InMemoryCompanyRepo()
    members = _InMemoryMemberRepo()
    verifications = _InMemoryVerificationRepo()
    audit_log = _InMemoryAuditLog()
    mailer = _FakeMailer()
    hasher = _FakeHasher()

    uc = RegisterUserUseCase(users, companies, members, verifications, hasher, mailer, audit_log, _FakeRateLimiter())
    raw_password = _pw()

    task = await uc.execute(
        email="Ana.Lopez@Vesotel.com",
        password=raw_password,
        first_name="Ana",
        last_name="Lopez",
    )

    assert isinstance(task, VerificationEmailTask)
    assert hasher.hash_calls == 1
    assert verifications.commits == 1
    assert verifications.rollbacks == 0
    # El correo aun no se envio hasta ejecutar send_verification_email tras el commit
    assert mailer.sent == []

    user = await users.get_by_email("ana.lopez@vesotel.com")
    assert user is not None
    assert user.role == UserRole.USER
    assert user.is_active is True
    assert user.email_verified_at is None
    assert user.must_change_password is False

    assert len(companies.companies) == 1
    company = next(iter(companies.companies.values()))
    assert company.name == "Empresa de Ana Lopez"
    assert company.is_managed is False
    assert company.is_active is True
    assert company.tax_config == {}
    assert company.settings == {}
    assert set(company.worklog_definitions.keys()) == {"por_horas", "por_dias", "fijo"}
    validated = contracts.WorklogDefinitions.model_validate(company.worklog_definitions)
    assert validated.root["por_horas"].unit == "hours"
    assert validated.root["por_dias"].unit == "days"
    assert validated.root["fijo"].unit == "fixed"
    for entry in validated.root.values():
        assert entry.is_active is True
        assert entry.options == []

    assert len(members.members) == 1
    member = members.members[0]
    assert member.user_id == user.id
    assert member.company_id == company.id
    assert member.role == CompanyRole.WORKER
    assert member.is_active is True
    assert member.sort_order == 1000
    assert member.is_gross is False

    await uc.send_verification_email(task)
    assert len(mailer.sent) == 1
    raw_token = mailer.sent[0]["token"]
    assert len(verifications.tokens) == 1
    stored = verifications.tokens[hash_verification_token(raw_token)]
    assert stored.user_id == user.id
    assert stored.used_at is None
    delta = stored.expires_at - datetime.now(UTC)
    assert timedelta(hours=23, minutes=59) <= delta <= timedelta(hours=24, minutes=1)

    assert len(audit_log.entries) == 1
    audit_entry = audit_log.entries[0]
    assert audit_entry["action"] == "user.registered"
    assert raw_password not in str(audit_entry)
    assert raw_token not in str(audit_entry)


async def test_register_user_existing_email_hashes_password_and_does_not_overwrite():
    """R-ACC-84: correo duplicado no sobrescribe, no envia correo pero iguala coste de hash."""
    users = _InMemoryUserRepo()
    existing = users.seed(
        User(
            id="u-existing",
            email="dup@vesotel.com",
            first_name="Original",
            last_name="User",
            email_verified_at=datetime.now(UTC),
        )
    )
    companies = _InMemoryCompanyRepo()
    members = _InMemoryMemberRepo()
    verifications = _InMemoryVerificationRepo()
    audit_log = _InMemoryAuditLog()
    mailer = _FakeMailer()
    hasher = _FakeHasher()

    uc = RegisterUserUseCase(users, companies, members, verifications, hasher, mailer, audit_log, _FakeRateLimiter())
    task = await uc.execute(email="DUP@vesotel.com", password=_pw(), first_name="Intruso", last_name="Test")

    assert task is None
    assert hasher.hash_calls == 1
    assert (await users.get_by_id(existing.id)).first_name == "Original"
    assert len(companies.companies) == 0
    assert len(members.members) == 0
    assert len(verifications.tokens) == 0
    assert len(mailer.sent) == 0
    assert len(audit_log.entries) == 0


async def test_register_user_truncates_company_name_to_120_chars():
    """R-ACC-75: nombre de empresa autonoma truncado a 120 caracteres."""
    users = _InMemoryUserRepo()
    companies = _InMemoryCompanyRepo()
    uc = RegisterUserUseCase(
        users,
        companies,
        _InMemoryMemberRepo(),
        _InMemoryVerificationRepo(),
        _FakeHasher(),
        _FakeMailer(),
        _InMemoryAuditLog(),
        _FakeRateLimiter(),
    )

    await uc.execute(
        email="largo@vesotel.com",
        password=_pw(),
        first_name="A" * 80,
        last_name="B" * 80,
    )

    company = next(iter(companies.companies.values()))
    assert len(company.name) <= 120
    assert company.name.startswith("Empresa de ")


async def test_register_user_rolls_back_on_db_error_and_logs_only_user_id_on_mail_error(caplog):
    """R-ACC-84: fallo de BD revierte transaccion; fallo de correo tras commit solo loguea user_id."""
    verifications_db_fail = _InMemoryVerificationRepo()
    uc_db_fail = RegisterUserUseCase(
        _InMemoryUserRepo(),
        _InMemoryCompanyRepo(fail_on_save=True),
        _InMemoryMemberRepo(),
        verifications_db_fail,
        _FakeHasher(),
        _FakeMailer(),
        _InMemoryAuditLog(),
        _FakeRateLimiter(),
    )
    with pytest.raises(RuntimeError):
        await uc_db_fail.execute(email="fail2@vesotel.com", password=_pw(), first_name="Fail", last_name="Db")
    assert verifications_db_fail.rollbacks == 1
    assert verifications_db_fail.commits == 0

    verifications = _InMemoryVerificationRepo()
    uc_mail_fail = RegisterUserUseCase(
        _InMemoryUserRepo(),
        _InMemoryCompanyRepo(),
        _InMemoryMemberRepo(),
        verifications,
        _FakeHasher(),
        _FakeMailer(fail=True),
        _InMemoryAuditLog(),
        _FakeRateLimiter(),
    )
    task = await uc_mail_fail.execute(email="fail@vesotel.com", password=_pw(), first_name="Fail", last_name="Mail")
    assert task is not None
    assert verifications.commits == 1
    assert verifications.rollbacks == 0

    with caplog.at_level(logging.ERROR):
        await uc_mail_fail.send_verification_email(task)

    assert task.user_id in caplog.text
    assert task.email not in caplog.text
    assert task.token not in caplog.text


async def test_verify_email_marks_verified_audits_and_rejects_reuse_expired_and_missing_uniformly():
    """R-ACC-85, R-AUD-30: verificacion de email, auditoria y error uniforme en reuso/caducidad/inexistente."""
    users = _InMemoryUserRepo()
    user = users.seed(User(id="u1", email="verif@vesotel.com", email_verified_at=None))
    verifications = _InMemoryVerificationRepo()
    audit_log = _InMemoryAuditLog()

    raw_valid = secrets.token_urlsafe(32)
    await verifications.create_token(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_verification_token(raw_valid),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    raw_expired = secrets.token_urlsafe(32)
    await verifications.create_token(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_verification_token(raw_expired),
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )

    uc = VerifyEmailUseCase(users, verifications, audit_log)
    await uc.execute(token=raw_valid)

    assert user.email_verified_at is not None
    assert verifications.tokens[hash_verification_token(raw_valid)].used_at is not None
    assert verifications.commits == 1
    assert len(audit_log.entries) == 1
    assert audit_log.entries[0]["action"] == "user.email_verified"
    assert raw_valid not in str(audit_log.entries[0])

    # Segundo uso, expirado e inexistente devuelven el mismo error generico
    for bad_token in (raw_valid, raw_expired, secrets.token_urlsafe(32)):
        with pytest.raises(BadRequestException) as exc:
            await uc.execute(token=bad_token)
        assert exc.value.message == MSG_INVALID_VERIFICATION_TOKEN


async def test_resend_verification_invalidates_previous_equalizes_work_and_logs_user_id_on_mail_error(caplog):
    """R-ACC-86: reenvio invalida previo, iguala trabajo en cuentas no elegibles y no falla si SMTP cae."""
    users = _InMemoryUserRepo()
    pending = users.seed(User(id="u1", email="pend@vesotel.com", first_name="Pend", email_verified_at=None))
    verified = users.seed(User(id="u2", email="ok@vesotel.com", email_verified_at=datetime.now(UTC)))
    inactive = users.seed(User(id="u3", email="off@vesotel.com", is_active=False, email_verified_at=None))

    verifications = _InMemoryVerificationRepo()
    old_raw = secrets.token_urlsafe(32)
    old_hash = hash_verification_token(old_raw)
    await verifications.create_token(
        EmailVerificationToken(
            user_id=pending.id,
            token_hash=old_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    mailer = _FakeMailer()
    uc = ResendVerificationUseCase(users, verifications, mailer, _FakeRateLimiter())

    assert await uc.execute(email="missing@vesotel.com") is None
    assert await uc.execute(email=verified.email) is None
    assert await uc.execute(email=inactive.email) is None
    assert mailer.sent == []
    # Cada rama no elegible ejecuta trabajo equivalente (invalidate + lookup + commit) sin tocar tokens reales
    assert len(verifications.invalidate_calls) == 3
    assert len(verifications.hash_lookups) == 3
    assert verifications.commits == 3
    assert all(uid not in {pending.id, verified.id, inactive.id} for uid in verifications.invalidate_calls)
    assert verifications.tokens[old_hash].used_at is None

    task = await uc.execute(email=pending.email)
    assert isinstance(task, VerificationEmailTask)
    assert verifications.tokens[old_hash].used_at is not None
    assert verifications.commits == 4

    await uc.send_verification_email(task)
    assert len(mailer.sent) == 1
    new_hash = hash_verification_token(mailer.sent[0]["token"])
    assert new_hash != old_hash
    assert verifications.tokens[new_hash].used_at is None

    uc_fail = ResendVerificationUseCase(
        users, _InMemoryVerificationRepo(), _FakeMailer(fail=True), _FakeRateLimiter()
    )
    fail_task = await uc_fail.execute(email=pending.email)
    assert fail_task is not None
    with caplog.at_level(logging.ERROR):
        await uc_fail.send_verification_email(fail_task)
    assert fail_task.user_id in caplog.text
    assert fail_task.email not in caplog.text
    assert fail_task.token not in caplog.text


async def test_issue_auth_session_blocks_unverified_user_but_allows_pa():
    """R-ACC-83: bloquea sesion de usuario sin verificar con mensaje propio distinto al de suspendido."""
    sessions = _InMemorySessionRepo()
    uc = IssueAuthSessionUseCase(sessions, _FakeTokenService())

    unverified = User(id="u1", email="u1@vesotel.com", is_active=True, email_verified_at=None)
    with pytest.raises(UnauthorizedDomainActionException) as exc:
        await uc.execute(user=unverified)
    assert "verificar" in exc.value.message.lower()
    assert "desactivada" not in exc.value.message.lower()
    assert sessions.sessions == []

    suspended = User(id="u2", email="u2@vesotel.com", is_active=False, email_verified_at=None)
    with pytest.raises(UnauthorizedDomainActionException) as exc_susp:
        await uc.execute(user=suspended)
    assert exc_susp.value.message == "Cuenta desactivada. Contacta con el administrador"

    pa = User(id="pa1", email="pa@vesotel.com", role=UserRole.ADMIN, is_active=True, email_verified_at=None)
    res = await uc.execute(user=pa)
    assert res.refresh_token is not None


async def test_create_autonomous_account_sets_has_password_flag():
    from src.access.application.use_cases.auth.register_user import create_autonomous_account

    users = _InMemoryUserRepo()
    companies = _InMemoryCompanyRepo()
    members = _InMemoryMemberRepo()
    audit = _InMemoryAuditLog()

    created_google = await create_autonomous_account(
        user_repo=users,
        company_repo=companies,
        member_repo=members,
        audit_log=audit,
        email="g@vesotel.com",
        first_name="G",
        last_name="User",
        hashed_password=f"hashed:{_pw()}",
        has_password=False,
        verified=True,
        source="google",
    )
    created_regular = await create_autonomous_account(
        user_repo=users,
        company_repo=companies,
        member_repo=members,
        audit_log=audit,
        email="r@vesotel.com",
        first_name="R",
        last_name="User",
        hashed_password=f"hashed:{_pw()}",
        verified=False,
        source="public_register",
    )

    assert created_google is not None and created_google[0].has_password is False
    assert created_regular is not None and created_regular[0].has_password is True
