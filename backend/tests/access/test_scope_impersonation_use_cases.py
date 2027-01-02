"""Pruebas unitarias de los casos de uso de cambio de empresa activa y suplantacion (#199)."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Optional

import access_policy
import pytest
from audit import AuditAction
from src.access.application.use_cases.auth.impersonate_user import ImpersonateUserUseCase
from src.access.application.use_cases.auth.stop_impersonation import StopImpersonationUseCase
from src.access.application.use_cases.auth.switch_scope import SwitchScopeUseCase
from src.access.domain.entities.user import User, UserRole
from src.access.domain.entities.user_session import UserSession
from src.access.domain.ports.auth_ports import RefreshTokenPayload, TokenBlacklistPort, TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import (
    AuthenticationException,
    BadRequestException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)


def _tok(prefix: str) -> str:
    return f"{prefix}:{secrets.token_urlsafe(12)}"


class _InMemoryUserRepo(UserRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.users: dict[str, User] = {}

    def seed(self, user: User) -> User:
        self.users[user.id] = user
        return user

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def get_by_email(self, email: str):
        return None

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
        raise NotImplementedError

    async def mark_email_verified(self, user_id: str, verified_at, *, commit: bool = True) -> None:
        return None

    async def get_password_hash(self, user_id: str):
        return None

    async def set_password(self, user_id: str, hashed_password: str, *, must_change_password: bool) -> None:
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
    def __init__(self):
        self.companies: dict[str, Company] = {}

    async def get_by_id(self, company_id: str):
        return self.companies.get(company_id)

    async def get_by_name(self, name: str):
        return None

    async def list_companies(self, *, skip: int = 0, limit: int = 100):
        return []

    async def count_companies(self):
        return 0

    async def save(self, company: Company):
        self.companies[company.id] = company
        return company

    async def delete(self, company_id: str):
        return None

    async def count_dependencies(self, company_id: str):
        return {}

    async def count_work_logs_by_types(self, company_id: str, shift_types):
        return {}

    async def count_member_rates_by_types(self, company_id: str, shift_types):
        return {}

    async def remove_shift_types_from_rates(self, company_id: str, shift_types):
        return None


class _InMemoryMemberRepo(CompanyMemberRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.members: dict[tuple[str, str], CompanyMember] = {}

    def seed(self, member: CompanyMember) -> CompanyMember:
        self.members[(member.user_id, member.company_id)] = member
        return member

    async def get_membership(self, user_id: str, company_id: str, *, for_update: bool = False):
        return self.members.get((user_id, company_id))

    async def get_active_membership(self, user_id: str, company_id: str):
        m = self.members.get((user_id, company_id))
        return m if m and m.is_active else None

    async def list_members_by_company(self, company_id: str, is_active: Optional[bool] = None):
        return []

    async def list_companies_by_user(self, user_id: str, is_active: Optional[bool] = None):
        return []

    async def list_manager_company_ids(self, user_id: str):
        return set()

    async def save(self, member: CompanyMember):
        return member

    async def delete(self, user_id: str, company_id: str):
        return None

    async def reorder(self, company_id: str, user_ids):
        return None

    async def count_work_logs(self, user_id: str, company_id: str):
        return 0


class _InMemorySessionRepo(UserSessionRepositoryPort):
    def __init__(self, events: list[str] | None = None):
        self.sessions: dict[str, UserSession] = {}
        self.by_token: dict[str, UserSession] = {}
        self.events = events if events is not None else []
        self.rotate_calls: list[dict] = []
        self._seq = 0

    def _insert(self, *, user_id: str, refresh_token: str, device_name: str | None, ip_address: str | None):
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

    async def create(self, *, user_id: str, refresh_token: str, device_name: str | None, ip_address: str | None):
        self.events.append("session.create")
        return self._insert(
            user_id=user_id, refresh_token=refresh_token, device_name=device_name, ip_address=ip_address
        )

    async def rotate(
        self,
        *,
        old_refresh_token: Optional[str],
        user_id: str,
        refresh_token: str,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> UserSession:
        # Un unico registro de evento: el caso de uso debe llamar a rotate y no a revoke ni a create por separado.
        self.events.append("session.rotate")
        self.rotate_calls.append(
            {
                "old_refresh_token": old_refresh_token,
                "user_id": user_id,
                "refresh_token": refresh_token,
                "device_name": device_name,
                "ip_address": ip_address,
            }
        )
        if old_refresh_token:
            old = self.by_token.get(old_refresh_token)
            if old is not None and old.is_active:
                old.is_active = False
                old.revoked_at = datetime.now(UTC)
        return self._insert(
            user_id=user_id, refresh_token=refresh_token, device_name=device_name, ip_address=ip_address
        )

    async def rotate_in_place(self, *, refresh_token: str, new_refresh_token: str) -> bool:
        return False

    async def touch_within_grace(self, refresh_token: str) -> bool:
        return False

    async def revoke_stale_for_device(self, *, user_id: str, device_name: str) -> int:
        return 0

    async def get_active_by_refresh_token(self, refresh_token: str):
        session = self.by_token.get(refresh_token)
        if session and session.is_active and session.revoked_at is None:
            return session
        return None

    async def revoke_by_refresh_token(self, refresh_token: str) -> bool:
        self.events.append("session.revoke")
        session = self.by_token.get(refresh_token)
        if not session or not session.is_active:
            return False
        session.is_active = False
        session.revoked_at = datetime.now(UTC)
        return True

    async def list_active_for_user(self, user_id: str):
        return [s for s in self.sessions.values() if s.user_id == user_id and s.is_active and s.revoked_at is None]

    async def revoke_by_id_for_user(self, session_id: str, user_id: str) -> bool:
        return False


class _FakeTokenService(TokenServicePort):
    def __init__(self):
        self.generated_calls: list[dict] = []
        self.impersonation_calls: list[dict] = []
        self.extracted_ids: tuple[str, str] | None = None
        # Dueno (sub) comun de access y refresh del admin de respaldo; None = tokens invalidos o de otro usuario.
        self.session_owner_id: str | None = None

    def create_provisional_2fa_token(self, user_id: str, *, expires_minutes: int = 5) -> str:
        return _tok("prov")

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
        return _tok("acc"), _tok("ref")

    def decode_refresh_token(self, refresh_token: str) -> RefreshTokenPayload | None:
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
        self.impersonation_calls.append(
            {
                "target_user_id": target_user_id,
                "admin_user_id": admin_user_id,
                "company_id": company_id,
                "expires_at": expires_at,
                "resolve_company": resolve_company,
            }
        )
        max_age = 600 if expires_at is None else max(int(expires_at.timestamp() - datetime.now(UTC).timestamp()), 1)
        return _tok("imp-acc"), _tok("imp-ref"), max_age

    def extract_impersonation_ids(self, tokens) -> Optional[tuple[str, str]]:
        # Doble: los tokens de suplantacion generados por _tok("imp-...") llevan prefijo "imp-".
        if any(token and str(token).startswith("imp-") for token in tokens):
            return self.extracted_ids
        return None

    def extract_session_owner_id(self, access_token, refresh_token) -> Optional[str]:
        # Doble: el dueno solo existe si ambos tokens estan presentes (firma, type y scope se prueban en infraestructura).
        if access_token is None or refresh_token is None:
            return None
        return self.session_owner_id

    def access_token_max_age_seconds(self) -> int:
        return 1800

    def refresh_token_max_age_seconds(self) -> int:
        return 2592000


class _FakeAuditLog(AuditLogPort):
    def __init__(self, events: list[str] | None = None):
        self.records: list[dict] = []
        self.commits = 0
        self.events = events if events is not None else []

    async def record(self, **kwargs) -> None:
        self.events.append("audit.record")
        self.records.append(kwargs)

    async def commit(self) -> None:
        self.commits += 1
        self.events.append("audit.commit")


class _FakeBlacklist(TokenBlacklistPort):
    def __init__(self, events: list[str] | None = None):
        self.blacklisted: list[tuple[str, int]] = []
        self.events = events if events is not None else []

    def blacklist_access_token(self, token: str, *, min_ttl: int = 0) -> None:
        self.events.append("blacklist.add")
        self.blacklisted.append((token, min_ttl))

    def is_blacklisted(self, token: str) -> bool:
        return any(blocked == token for blocked, _ in self.blacklisted)


def _make_user(user_id: str = "u-1", *, role: UserRole = UserRole.USER) -> User:
    return User(id=user_id, email=f"{user_id}@vesotel.com", first_name="Test", last_name="User", role=role)


# --- SwitchScopeUseCase ---


@pytest.mark.asyncio
async def test_switch_scope_member_success_rotates_session_and_keeps_device_name():
    """R-ACC-38: switch-scope emite tokens nuevos sin aceptar el rol del cliente y rota la sesion."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-1"] = Company(id="c-1", name="Uno", is_active=True)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-1", role=CompanyRole.WORKER, is_active=True))
    session_repo = _InMemorySessionRepo()
    old_refresh = _tok("old-ref")
    old_session = await session_repo.create(
        user_id="u-1", refresh_token=old_refresh, device_name="Firefox", ip_address="10.0.0.1"
    )
    tokens = _FakeTokenService()
    uc = SwitchScopeUseCase(company_repo, member_repo, session_repo, tokens)

    result = await uc.execute(
        user=_make_user("u-1"),
        company_id="c-1",
        view_as=None,
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=old_refresh,
        device_name="Chrome",
        ip_address="127.0.0.1",
    )

    assert old_session.is_active is False
    assert len(session_repo.sessions) == 2
    new_session = session_repo.by_token[result.refresh_token]
    assert new_session.device_name == "Firefox"
    assert tokens.generated_calls == [
        {"user_id": "u-1", "company_id": "c-1", "scope": "full", "force_none": False, "view_as": None}
    ]


@pytest.mark.asyncio
async def test_switch_scope_rotates_own_session_with_a_single_repository_call():
    """R-ACC-38: la rotacion de sesion es una sola operacion atomica: no se llama a revoke ni a create por separado."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-1"] = Company(id="c-1", name="Uno", is_active=True)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-1", role=CompanyRole.WORKER, is_active=True))
    session_repo = _InMemorySessionRepo()
    old_refresh = _tok("old-ref")
    await session_repo.create(user_id="u-1", refresh_token=old_refresh, device_name="Firefox", ip_address="10.0.0.1")
    session_repo.events.clear()
    uc = SwitchScopeUseCase(company_repo, member_repo, session_repo, _FakeTokenService())

    result = await uc.execute(
        user=_make_user("u-1"),
        company_id="c-1",
        view_as=None,
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=old_refresh,
        device_name="Chrome",
        ip_address="127.0.0.1",
    )

    assert session_repo.events == ["session.rotate"]
    assert session_repo.rotate_calls == [
        {
            "old_refresh_token": old_refresh,
            "user_id": "u-1",
            "refresh_token": result.refresh_token,
            "device_name": "Firefox",
            "ip_address": "127.0.0.1",
        }
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("old_session_state", ["unknown_token", "foreign_user"])
async def test_switch_scope_rotate_drops_old_refresh_when_not_own_session(old_session_state):
    """R-ACC-38: sin sesion antigua propia, rotate recibe old_refresh_token=None y conserva el device_name de la peticion."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-1"] = Company(id="c-1", name="Uno", is_active=True)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-1", is_active=True))
    session_repo = _InMemorySessionRepo()
    old_refresh = _tok("old-ref")
    foreign_session = None
    if old_session_state == "foreign_user":
        foreign_session = await session_repo.create(
            user_id="u-other", refresh_token=old_refresh, device_name="Safari", ip_address=None
        )
    session_repo.events.clear()
    uc = SwitchScopeUseCase(company_repo, member_repo, session_repo, _FakeTokenService())

    result = await uc.execute(
        user=_make_user("u-1"),
        company_id="c-1",
        view_as=None,
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=old_refresh,
        device_name="Chrome",
        ip_address="127.0.0.1",
    )

    assert session_repo.events == ["session.rotate"]
    assert session_repo.rotate_calls[0]["old_refresh_token"] is None
    assert session_repo.rotate_calls[0]["device_name"] == "Chrome"
    assert session_repo.rotate_calls[0]["refresh_token"] == result.refresh_token
    if foreign_session is not None:
        assert foreign_session.is_active is True


@pytest.mark.asyncio
async def test_switch_scope_does_not_revoke_foreign_refresh_session():
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-1"] = Company(id="c-1", name="Uno", is_active=True)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-1", is_active=True))
    session_repo = _InMemorySessionRepo()
    foreign_refresh = _tok("foreign")
    foreign_session = await session_repo.create(
        user_id="u-other", refresh_token=foreign_refresh, device_name="Safari", ip_address=None
    )
    uc = SwitchScopeUseCase(company_repo, member_repo, session_repo, _FakeTokenService())

    result = await uc.execute(
        user=_make_user("u-1"),
        company_id="c-1",
        view_as=None,
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=foreign_refresh,
        device_name="Chrome",
        ip_address="127.0.0.1",
    )

    assert foreign_session.is_active is True
    assert session_repo.by_token[result.refresh_token].device_name == "Chrome"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "expected_exc", "expected_msg"),
    [
        ("no_company_id", BadRequestException, "company_id is required"),
        ("view_as", UnauthorizedDomainActionException, "Solo el administrador de la plataforma puede usar 'ver como'"),
        ("missing_company", UnauthorizedDomainActionException, access_policy.MSG_NO_ACCESS),
        ("no_membership", UnauthorizedDomainActionException, access_policy.MSG_NO_ACCESS),
        ("inactive_membership", UnauthorizedDomainActionException, access_policy.MSG_NO_ACCESS),
        ("suspended_company", UnauthorizedDomainActionException, access_policy.MSG_SUSPENDED),
    ],
)
async def test_switch_scope_member_rejections(scenario, expected_exc, expected_msg):
    """R-ACC-39, R-ACC-61: sin company_id 400; inexistente/ajena/inactiva 403 neutro; suspendida 403."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-ok"] = Company(id="c-ok", name="Ok", is_active=True)
    company_repo.companies["c-susp"] = Company(id="c-susp", name="Susp", is_active=False)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-susp", is_active=True))
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-inact", is_active=False))
    company_repo.companies["c-inact"] = Company(id="c-inact", name="Inact", is_active=True)
    uc = SwitchScopeUseCase(company_repo, member_repo, _InMemorySessionRepo(), _FakeTokenService())

    cid_map = {
        "no_company_id": None,
        "view_as": "c-ok",
        "missing_company": "c-missing",
        "no_membership": "c-ok",
        "inactive_membership": "c-inact",
        "suspended_company": "c-susp",
    }
    view_as = "worker" if scenario == "view_as" else None

    with pytest.raises(expected_exc) as exc_info:
        await uc.execute(
            user=_make_user("u-1"),
            company_id=cid_map[scenario],
            view_as=view_as,
            token_scope="full",
            token_exp=None,
            admin_user_id=None,
            old_refresh_token=None,
            device_name=None,
            ip_address=None,
        )
    assert exc_info.value.message == expected_msg


@pytest.mark.asyncio
async def test_switch_scope_platform_admin_branches():
    """R-ACC-37 (contexto neutro sin company_id) y parte vigente de R-ACC-40 (404 si no existe, suspendidas permitidas)."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-susp"] = Company(id="c-susp", name="Susp", is_active=False)
    tokens = _FakeTokenService()
    uc = SwitchScopeUseCase(company_repo, _InMemoryMemberRepo(), _InMemorySessionRepo(), tokens)
    pa = _make_user("pa-1", role=UserRole.ADMIN)

    await uc.execute(
        user=pa,
        company_id=None,
        view_as=None,
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=None,
        device_name=None,
        ip_address=None,
    )
    assert tokens.generated_calls[-1]["force_none"] is True

    with pytest.raises(ValidationDomainException):
        await uc.execute(
            user=pa,
            company_id=None,
            view_as="worker",
            token_scope="full",
            token_exp=None,
            admin_user_id=None,
            old_refresh_token=None,
            device_name=None,
            ip_address=None,
        )

    with pytest.raises(EntityNotFoundException):
        await uc.execute(
            user=pa,
            company_id="c-missing",
            view_as=None,
            token_scope="full",
            token_exp=None,
            admin_user_id=None,
            old_refresh_token=None,
            device_name=None,
            ip_address=None,
        )

    await uc.execute(
        user=pa,
        company_id="c-susp",
        view_as="worker",
        token_scope="full",
        token_exp=None,
        admin_user_id=None,
        old_refresh_token=None,
        device_name=None,
        ip_address=None,
    )
    assert tokens.generated_calls[-1] == {
        "user_id": "pa-1",
        "company_id": "c-susp",
        "scope": "full",
        "force_none": False,
        "view_as": "worker",
    }


@pytest.mark.asyncio
async def test_switch_scope_impersonated_preserves_expiration_and_requires_claims():
    """R-ACC-42: durante suplantacion, switch-scope cambia entre empresas activas conservando la exp restante."""
    company_repo = _InMemoryCompanyRepo()
    company_repo.companies["c-1"] = Company(id="c-1", name="Uno", is_active=True)
    member_repo = _InMemoryMemberRepo()
    member_repo.seed(CompanyMember(user_id="u-1", company_id="c-1", is_active=True))
    tokens = _FakeTokenService()
    uc = SwitchScopeUseCase(company_repo, member_repo, _InMemorySessionRepo(), tokens)

    with pytest.raises(AuthenticationException):
        await uc.execute(
            user=_make_user("u-1"),
            company_id="c-1",
            view_as=None,
            token_scope="impersonated",
            token_exp=None,
            admin_user_id="pa-1",
            old_refresh_token=None,
            device_name=None,
            ip_address=None,
        )

    future_exp = (datetime.now(UTC) + timedelta(minutes=5)).timestamp()
    result = await uc.execute(
        user=_make_user("u-1"),
        company_id="c-1",
        view_as=None,
        token_scope="impersonated",
        token_exp=future_exp,
        admin_user_id="pa-1",
        old_refresh_token=None,
        device_name=None,
        ip_address=None,
    )

    assert len(tokens.impersonation_calls) == 1
    assert tokens.impersonation_calls[0]["resolve_company"] is False
    assert tokens.impersonation_calls[0]["company_id"] == "c-1"
    assert 290 <= result.access_max_age <= 305


# --- ImpersonateUserUseCase ---


@pytest.mark.asyncio
async def test_impersonate_user_audits_before_session_and_handles_backups():
    """R-ACC-51, R-ACC-52, R-ACC-67, R-AUD-01, R-AUD-23: token 10 min, backup PA y auditoria en misma transaccion."""
    events: list[str] = []
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("u-target"))
    session_repo = _InMemorySessionRepo(events)
    audit_log = _FakeAuditLog(events)
    tokens = _FakeTokenService()
    uc = ImpersonateUserUseCase(user_repo, session_repo, tokens, audit_log)

    admin_acc = _tok("admin-acc")
    admin_ref = _tok("admin-ref")
    res = await uc.execute(
        admin_user_id="pa-1",
        admin_email="pa@vesotel.com",
        target_user_id="u-target",
        current_access_token=admin_acc,
        current_refresh_token=admin_ref,
        existing_admin_refresh_token=None,
        ip_address="127.0.0.1",
    )

    assert events == ["audit.record", "session.create"]
    assert audit_log.records[0]["action"] == AuditAction.IMPERSONATION_STARTED
    assert audit_log.records[0]["actor_id"] == "pa-1"
    assert audit_log.records[0]["target_user_id"] == "u-target"
    assert res.tokens.access_max_age == 600
    assert res.backup_access_token == admin_acc
    assert res.backup_refresh_token == admin_ref
    assert session_repo.by_token[res.tokens.refresh_token].device_name == "IMPERSONATED by Admin (pa@vesotel.com)"

    # Suplantacion anidada: no sobrescribe backup existente
    res_nested = await uc.execute(
        admin_user_id="pa-1",
        admin_email="pa@vesotel.com",
        target_user_id="u-target",
        current_access_token=_tok("other"),
        current_refresh_token=_tok("other-ref"),
        existing_admin_refresh_token=admin_ref,
        ip_address="127.0.0.1",
    )
    assert res_nested.backup_access_token is None
    assert res_nested.backup_refresh_token is None


@pytest.mark.asyncio
async def test_impersonate_user_missing_target_raises_not_found():
    uc = ImpersonateUserUseCase(_InMemoryUserRepo(), _InMemorySessionRepo(), _FakeTokenService(), _FakeAuditLog())
    with pytest.raises(EntityNotFoundException):
        await uc.execute(
            admin_user_id="pa-1",
            admin_email="pa@vesotel.com",
            target_user_id="u-missing",
            current_access_token=None,
            current_refresh_token=None,
            existing_admin_refresh_token=None,
            ip_address=None,
        )


@pytest.mark.asyncio
async def test_impersonate_user_rejects_self_target_without_session_or_audit():
    """R-ACC-50, R-ACC-87: un PA no puede suplantarse a si mismo; no se crea sesion ni se audita el inicio."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    audit_log = _FakeAuditLog()
    uc = ImpersonateUserUseCase(user_repo, session_repo, _FakeTokenService(), audit_log)

    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(
            admin_user_id="pa-1",
            admin_email="pa@vesotel.com",
            target_user_id="pa-1",
            current_access_token=None,
            current_refresh_token=None,
            existing_admin_refresh_token=None,
            ip_address=None,
        )

    assert session_repo.sessions == {}
    assert audit_log.records == []


@pytest.mark.asyncio
async def test_impersonate_user_rejects_platform_admin_target_without_session_or_audit():
    """R-ACC-50, R-ACC-87: un PA no puede suplantar a otro PA; no se crea sesion ni se audita el inicio."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-target", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    audit_log = _FakeAuditLog()
    uc = ImpersonateUserUseCase(user_repo, session_repo, _FakeTokenService(), audit_log)

    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(
            admin_user_id="pa-1",
            admin_email="pa@vesotel.com",
            target_user_id="pa-target",
            current_access_token=None,
            current_refresh_token=None,
            existing_admin_refresh_token=None,
            ip_address=None,
        )

    assert session_repo.sessions == {}
    assert audit_log.records == []


# --- StopImpersonationUseCase ---


@pytest.mark.asyncio
async def test_stop_impersonation_audits_and_restores_or_clears():
    """R-ACC-52, R-ACC-67, R-AUD-24: restaura cookies de respaldo del PA y registra impersonation.ended."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    tokens.session_owner_id = "pa-1"
    audit_log = _FakeAuditLog()
    uc = StopImpersonationUseCase(user_repo, _InMemorySessionRepo(), tokens, _FakeBlacklist(), audit_log)

    admin_acc = _tok("admin-acc")
    admin_ref = _tok("admin-ref")
    res = await uc.execute(
        access_token=_tok("imp-acc"),
        refresh_token=_tok("imp-ref"),
        admin_access_token=admin_acc,
        admin_refresh_token=admin_ref,
    )

    assert res.restored is True
    assert res.message == "Returned to admin session"
    assert res.access_token == admin_acc
    assert res.refresh_token == admin_ref
    assert audit_log.commits == 1
    assert audit_log.records[0]["action"] == AuditAction.IMPERSONATION_ENDED
    assert audit_log.records[0]["actor_id"] == "pa-1"
    assert audit_log.records[0]["target_user_id"] == "u-target"

    # Sin backup y con admin borrado en BD -> actor_id=None, restored=False
    tokens.extracted_ids = ("pa-deleted", "u-target")
    res_no_backup = await uc.execute(
        access_token=_tok("imp-acc"),
        refresh_token=None,
        admin_access_token=None,
        admin_refresh_token=None,
    )
    assert res_no_backup.restored is False
    assert res_no_backup.message == "Impersonation ended (no backup found)"
    assert audit_log.records[1]["actor_id"] is None

    # Sin token de suplantacion -> sin auditoria
    tokens.extracted_ids = None
    await uc.execute(access_token=None, refresh_token=None, admin_access_token=None, admin_refresh_token=None)
    assert len(audit_log.records) == 2


@pytest.mark.asyncio
async def test_stop_impersonation_blacklists_only_the_impersonated_access_token():
    """R-ACC-66, R-ACC-67: un access token de suplantacion va a la lista negra una vez; un refresh normal no se revoca."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    blacklist = _FakeBlacklist()
    uc = StopImpersonationUseCase(user_repo, session_repo, tokens, blacklist, _FakeAuditLog())
    imp_access = _tok("imp-acc")

    await uc.execute(
        access_token=imp_access,
        refresh_token=_tok("normal-ref"),
        admin_access_token=None,
        admin_refresh_token=None,
    )

    assert blacklist.blacklisted == [(imp_access, 2592000)]
    assert "session.revoke" not in session_repo.events


@pytest.mark.asyncio
async def test_stop_impersonation_revokes_the_impersonated_refresh_session_once():
    """R-ACC-66, R-ACC-67: un refresh de suplantacion revoca su sesion del objetivo (una vez); el access normal no va a lista negra."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    imp_refresh = _tok("imp-ref")
    target_session = await session_repo.create(
        user_id="u-target", refresh_token=imp_refresh, device_name="IMPERSONATED by Admin (pa@vesotel.com)", ip_address=None
    )
    session_repo.events.clear()
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    blacklist = _FakeBlacklist()
    uc = StopImpersonationUseCase(user_repo, session_repo, tokens, blacklist, _FakeAuditLog())

    await uc.execute(
        access_token=_tok("normal-acc"),
        refresh_token=imp_refresh,
        admin_access_token=None,
        admin_refresh_token=None,
    )

    assert session_repo.events == ["session.revoke"]
    assert target_session.is_active is False
    # El refresh de suplantacion tambien va a la lista negra (R-ACC-67); el access normal no.
    assert blacklist.blacklisted == [(imp_refresh, 2592000)]


@pytest.mark.asyncio
async def test_stop_impersonation_without_impersonated_tokens_skips_blacklist_and_revocation():
    """R-ACC-66: sin tokens de suplantacion no hay lista negra, ni revocacion, ni auditoria de fin."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    tokens = _FakeTokenService()
    blacklist = _FakeBlacklist()
    audit_log = _FakeAuditLog()
    uc = StopImpersonationUseCase(user_repo, session_repo, tokens, blacklist, audit_log)

    await uc.execute(
        access_token=_tok("normal-acc"),
        refresh_token=_tok("normal-ref"),
        admin_access_token=None,
        admin_refresh_token=None,
    )

    assert blacklist.blacklisted == []
    assert session_repo.events == []
    assert audit_log.records == []


@pytest.mark.asyncio
async def test_repeated_stop_impersonation_with_same_tokens_audits_once():
    """R-ACC-67: repetir el fin de suplantacion con los mismos tokens no duplica IMPERSONATION_ENDED ni el commit."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    tokens.session_owner_id = "pa-1"
    audit_log = _FakeAuditLog()
    uc = StopImpersonationUseCase(user_repo, _InMemorySessionRepo(), tokens, _FakeBlacklist(), audit_log)
    imp_access = _tok("imp-acc")
    imp_refresh = _tok("imp-ref")
    admin_acc = _tok("admin-acc")
    admin_ref = _tok("admin-ref")

    first = await uc.execute(
        access_token=imp_access,
        refresh_token=imp_refresh,
        admin_access_token=admin_acc,
        admin_refresh_token=admin_ref,
    )
    second = await uc.execute(
        access_token=imp_access,
        refresh_token=imp_refresh,
        admin_access_token=admin_acc,
        admin_refresh_token=admin_ref,
    )

    assert first.restored is True
    assert second.restored is True
    assert [r["action"] for r in audit_log.records] == [AuditAction.IMPERSONATION_ENDED]
    assert audit_log.commits == 1


@pytest.mark.asyncio
async def test_stop_impersonation_blacklists_access_and_refresh_only_after_audit_commit():
    """R-ACC-67: tras registrar y confirmar la auditoria, el access y el refresh de suplantacion van a la lista negra
    con min_ttl igual a la duracion del refresh."""
    events: list[str] = []
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    tokens.session_owner_id = "pa-1"
    blacklist = _FakeBlacklist(events)
    audit_log = _FakeAuditLog(events)
    uc = StopImpersonationUseCase(user_repo, _InMemorySessionRepo(events), tokens, blacklist, audit_log)
    imp_access = _tok("imp-acc")
    imp_refresh = _tok("imp-ref")

    await uc.execute(
        access_token=imp_access,
        refresh_token=imp_refresh,
        admin_access_token=None,
        admin_refresh_token=None,
    )

    assert blacklist.blacklisted == [(imp_access, 2592000), (imp_refresh, 2592000)]
    ordered = [event for event in events if event in ("audit.commit", "blacklist.add")]
    assert ordered == ["audit.commit", "blacklist.add", "blacklist.add"]


@pytest.mark.asyncio
@pytest.mark.parametrize("owner", ["otro", None], ids=["dueno_distinto", "tokens_invalidos"])
async def test_stop_impersonation_does_not_restore_admin_backup_owned_by_another_user(owner):
    """R-ACC-52, R-ACC-67: si el access/refresh del PA de respaldo no pertenecen al admin del token de suplantacion
    (o no son validos), no se restaura nada, pero la suplantacion se audita igualmente."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    tokens.session_owner_id = owner
    audit_log = _FakeAuditLog()
    uc = StopImpersonationUseCase(user_repo, _InMemorySessionRepo(), tokens, _FakeBlacklist(), audit_log)

    res = await uc.execute(
        access_token=_tok("imp-acc"),
        refresh_token=_tok("imp-ref"),
        admin_access_token=_tok("admin-acc"),
        admin_refresh_token=_tok("admin-ref"),
    )

    assert res.restored is False
    assert res.message == "Impersonation ended (no backup found)"
    assert res.access_token is None
    assert res.refresh_token is None
    assert len(audit_log.records) == 1
    assert audit_log.records[0]["action"] == AuditAction.IMPERSONATION_ENDED
    assert audit_log.commits == 1


@pytest.mark.asyncio
async def test_stop_impersonation_with_access_already_blacklisted_skips_audit_but_blacklists_new_refresh():
    """R-ACC-67: si el access de suplantacion ya estaba en la lista negra no se audita de nuevo, pero un refresh de
    suplantacion nuevo entra en la lista negra y su sesion se revoca."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    session_repo = _InMemorySessionRepo()
    imp_access = _tok("imp-acc")
    imp_refresh = _tok("imp-ref")
    target_session = await session_repo.create(
        user_id="u-target", refresh_token=imp_refresh, device_name="IMPERSONATED by Admin (pa@vesotel.com)", ip_address=None
    )
    session_repo.events.clear()
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    blacklist = _FakeBlacklist()
    blacklist.blacklisted.append((imp_access, 2592000))
    audit_log = _FakeAuditLog()
    uc = StopImpersonationUseCase(user_repo, session_repo, tokens, blacklist, audit_log)

    await uc.execute(
        access_token=imp_access,
        refresh_token=imp_refresh,
        admin_access_token=None,
        admin_refresh_token=None,
    )

    assert audit_log.records == []
    assert audit_log.commits == 0
    assert (imp_refresh, 2592000) in blacklist.blacklisted
    assert target_session.is_active is False
    assert session_repo.events == ["session.revoke"]


@pytest.mark.asyncio
async def test_stop_impersonation_does_not_restore_blacklisted_admin_access_token():
    """R-ACC-52, R-ACC-67: un access de respaldo del PA que esta en la lista negra no se devuelve como cookie, aunque
    access y refresh de respaldo sean del mismo dueno."""
    user_repo = _InMemoryUserRepo()
    user_repo.seed(_make_user("pa-1", role=UserRole.ADMIN))
    tokens = _FakeTokenService()
    tokens.extracted_ids = ("pa-1", "u-target")
    tokens.session_owner_id = "pa-1"
    admin_acc = _tok("admin-acc")
    blacklist = _FakeBlacklist()
    blacklist.blacklisted.append((admin_acc, 2592000))
    uc = StopImpersonationUseCase(user_repo, _InMemorySessionRepo(), tokens, blacklist, _FakeAuditLog())

    res = await uc.execute(
        access_token=_tok("imp-acc"),
        refresh_token=_tok("imp-ref"),
        admin_access_token=admin_acc,
        admin_refresh_token=_tok("admin-ref"),
    )

    assert res.restored is False
    assert res.access_token is None
    assert res.refresh_token is None
