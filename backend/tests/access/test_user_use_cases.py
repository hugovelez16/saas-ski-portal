"""Casos de uso de usuarios con repositorios y puertos en memoria (#197)."""

import logging
import secrets
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from audit import AuditAction
from src.access.application.use_cases.user.change_my_password import ChangeMyPasswordUseCase
from src.access.application.use_cases.user.create_user import CreateUserUseCase
from src.access.application.use_cases.user.get_user import GetUserUseCase
from src.access.application.use_cases.user.request_first_password_setup import RequestFirstPasswordSetupUseCase
from src.access.application.use_cases.user.reset_user_password import ResetUserPasswordUseCase
from src.access.application.use_cases.user.reset_user_two_factor import ResetUserTwoFactorUseCase
from src.access.application.use_cases.user.set_user_status import SetUserStatusUseCase
from src.access.application.use_cases.user.update_my_profile import UpdateMyProfileUseCase
from src.access.application.use_cases.user.update_user import UpdateUserUseCase
from src.access.domain.entities.user import User, UserRole
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.security_ports import PasswordHasherPort, TwoFactorFailureStorePort, UserMailerPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import (
    BadRequestException,
    ConflictException,
    EmailDeliveryException,
    EntityNotFoundException,
    RateLimitExceededException,
    UnauthorizedDomainActionException,
    ValidationDomainException,
)

# Generada en cada ejecucion: ninguna credencial de prueba va como literal (CLAUDE.md, regla 9).
NEW_PASSWORD = secrets.token_urlsafe(12)


class _Journal:
    """Registro ordenado de efectos para comprobar el orden de operaciones."""

    def __init__(self):
        self.events: list[str] = []


class _InMemoryUserRepo(UserRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self, journal: _Journal | None = None, active_admins: int = 2):
        self.users: dict[str, User] = {}
        self.hashes: dict[str, str] = {}
        self.journal = journal or _Journal()
        self.active_admins = active_admins
        self.count_calls: list[bool] = []
        self.password_flags: dict[str, bool] = {}
        self.set_password_calls: list[dict] = []
        self.add_calls: list[dict] = []
        self.pending: set[str] = set()
        self._seq = 0

    def seed(self, user: User, password_hash: str = "hash") -> User:
        self.users[user.id] = user
        self.hashes[user.id] = password_hash
        return user

    async def get_by_id(self, user_id, *, for_update: bool = False):
        return self.users.get(user_id)

    async def get_by_email(self, email):
        return next((u for u in self.users.values() if u.email.lower() == email.strip().lower()), None)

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

    async def list_users(self, skip=0, limit=100):
        return list(self.users.values())[skip : skip + limit]

    async def save(self, user):
        self.journal.events.append("save")
        self.users[user.id] = user
        return user

    async def update_status(self, user_id, is_active):
        user = self.users.get(user_id)
        if user:
            user.is_active = is_active
        return user

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        self.count_calls.append(for_update)
        return self.active_admins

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
        self._seq += 1
        self.journal.events.append("add")
        self.add_calls.append({"email": email, "commit": commit})
        user = User(
            id=f"new-{self._seq}",
            email=email,
            first_name=first_name or "",
            last_name=last_name or "",
            must_change_password=must_change_password,
            has_password=has_password,
            email_verified_at=datetime.now(UTC) if verified else None,
        )
        self.users[user.id] = user
        self.hashes[user.id] = hashed_password
        if not commit:
            # Sin commit el alta queda pendiente en la transaccion hasta commit o rollback.
            self.pending.add(user.id)
        return user

    async def rollback(self) -> None:
        self.journal.events.append("rollback")
        for user_id in self.pending:
            self.users.pop(user_id, None)
            self.hashes.pop(user_id, None)
        self.pending.clear()

    async def mark_email_verified(self, user_id, verified_at, *, commit: bool = True) -> None:
        if user_id in self.users:
            self.users[user_id].email_verified_at = verified_at

    async def get_password_hash(self, user_id):
        return self.hashes.get(user_id)

    async def set_password(self, user_id, hashed_password, *, must_change_password, keep_refresh_token_hash=None):
        self.hashes[user_id] = hashed_password
        self.password_flags[user_id] = must_change_password
        if user_id in self.users:
            self.users[user_id].must_change_password = must_change_password
            self.users[user_id].has_password = True
        self.set_password_calls.append(
            {
                "user_id": user_id,
                "hashed_password": hashed_password,
                "must_change_password": must_change_password,
                "keep_refresh_token_hash": keep_refresh_token_hash,
            }
        )

    async def disable_two_factor(self, user_id):
        self.journal.events.append("disable_two_factor")
        user = self.users[user_id]
        user.is_2fa_enabled = False
        user.has_otp_secret = False

    async def get_otp_secret(self, user_id):
        return None

    async def set_two_factor_secret(self, user_id, encrypted_secret):
        user = self.users[user_id]
        user.is_2fa_enabled = False
        user.has_otp_secret = True

    async def enable_two_factor(self, user_id):
        self.users[user_id].is_2fa_enabled = True

    async def clear_two_factor(self, user_id):
        user = self.users[user_id]
        user.is_2fa_enabled = False
        user.has_otp_secret = False


class _RacingUserRepo(_InMemoryUserRepo):
    """Doble que devuelve snapshots independientes e intercala una tx concurrente tras la lectura sin bloqueo."""

    def __init__(self, journal: _Journal | None = None, active_admins: int = 2, on_after_unlocked_read=None):
        super().__init__(journal=journal, active_admins=active_admins)
        self.on_after_unlocked_read = on_after_unlocked_read
        self._raced = False

    async def get_by_id(self, user_id, *, for_update: bool = False):
        user = self.users.get(user_id)
        snapshot = replace(user) if user is not None else None
        if not for_update and not self._raced and self.on_after_unlocked_read is not None:
            self._raced = True
            self.on_after_unlocked_read(self)
        return snapshot


class _FakeAudit(AuditLogPort):
    def __init__(self, journal: _Journal | None = None):
        self.records: list[dict] = []
        self.journal = journal or _Journal()

    async def record(self, **kwargs) -> None:
        self.journal.events.append("audit")
        self.records.append(kwargs)

    async def commit(self) -> None:
        return None


class _FakeHasher(PasswordHasherPort):
    def __init__(self):
        self.hashed: list[str] = []

    def hash(self, plain: str) -> str:
        self.hashed.append(plain)
        return f"h({plain})"

    def verify(self, plain: str, hashed: str) -> bool:
        return hashed == f"h({plain})"


class _FakeMailer(UserMailerPort):
    def __init__(self, fail: bool = False, journal: _Journal | None = None):
        self.welcome: list[str] = []
        self.resets: list[str] = []
        self.setups: list[str] = []
        self.fail = fail
        self.journal = journal or _Journal()

    async def send_welcome(self, email: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.journal.events.append("welcome")
        self.welcome.append(email)

    async def send_password_reset(self, email: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.resets.append(email)

    async def send_password_setup(self, email: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.setups.append(email)


class _FakeRateLimiter(RateLimiterPort):
    def __init__(self, *, error: Exception | None = None):
        self.hits: list[tuple[str, int, int]] = []
        self.error = error

    def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        self.hits.append((key, limit, window_seconds))
        if self.error is not None:
            raise self.error


class _FakeFailureStore(TwoFactorFailureStorePort):
    def __init__(self, journal: _Journal | None = None):
        self.cleared: list[str] = []
        self.journal = journal or _Journal()

    def clear(self, user_id: str) -> None:
        self.journal.events.append("clear")
        self.cleared.append(user_id)


class _RecordingUseCase:
    def __init__(self, name: str, journal: _Journal):
        self.name = name
        self.journal = journal
        self.calls: list[dict] = []

    async def execute(self, **kwargs):
        self.journal.events.append(self.name)
        self.calls.append(kwargs)


def _user(user_id="u-1", *, role=UserRole.USER, is_active=True, email=None, **extra) -> User:
    return User(id=user_id, email=email or f"{user_id}@test.com", role=role, is_active=is_active, **extra)


def _create_uc(journal=None, *, repo=None, mailer=None):
    journal = journal or _Journal()
    repo = repo or _InMemoryUserRepo(journal)
    hasher = _FakeHasher()
    mailer = mailer or _FakeMailer(journal=journal)
    limit = _RecordingUseCase("check_limit", journal)
    add_member = _RecordingUseCase("add_member", journal)
    uc = CreateUserUseCase(repo, hasher, mailer, limit, add_member)
    return uc, repo, hasher, mailer, limit, add_member, journal


# --- CreateUser ---


async def test_create_user_rejects_duplicate_email_with_bad_request():
    uc, repo, *_ = _create_uc()
    repo.seed(_user(email="dup@test.com"))

    with pytest.raises(BadRequestException, match="Email already registered"):
        await uc.execute(
            actor_id="pa", email="dup@test.com", first_name="A", last_name="B", company_id=None, send_email=False
        )


async def test_create_user_checks_limit_before_creating_and_adds_member_after():
    uc, repo, hasher, mailer, limit, add_member, journal = _create_uc()

    created = await uc.execute(
        actor_id="pa", email="new@test.com", first_name="A", last_name="B", company_id="c-1", send_email=True
    )

    # #295: el correo de bienvenida sale tras la membresia, nunca antes (R-ACC-11).
    assert journal.events == ["check_limit", "add", "add_member", "welcome"]
    assert repo.add_calls == [{"email": "new@test.com", "commit": False}]
    assert limit.calls[0]["company_id"] == "c-1"
    assert add_member.calls == [
        {"actor_id": "pa", "company_id": "c-1", "email": created.email, "confirm_over_limit": False}
    ]
    assert limit.calls[0]["confirm_over_limit"] is False
    assert mailer.welcome == ["new@test.com"]


async def test_create_user_limit_failure_creates_nothing():
    uc, repo, _hasher, _mailer, limit, _add_member, _journal = _create_uc()

    async def _boom(**kwargs):
        raise ConflictException("limite")

    limit.execute = _boom

    with pytest.raises(ConflictException):
        await uc.execute(
            actor_id="pa", email="new@test.com", first_name="A", last_name="B", company_id="c-1", send_email=True
        )

    assert repo.users == {}


async def test_create_user_uses_random_hashed_password_and_forces_change():
    uc, repo, hasher, *_ = _create_uc()

    first = await uc.execute(
        actor_id="pa", email="a@test.com", first_name="A", last_name="B", company_id=None, send_email=False
    )
    await uc.execute(
        actor_id="pa", email="b@test.com", first_name="A", last_name="B", company_id=None, send_email=False
    )

    assert first.must_change_password is True
    assert len(hasher.hashed) == 2 and hasher.hashed[0] != hasher.hashed[1]
    assert len(hasher.hashed[0]) >= 32
    assert repo.hashes[first.id] == f"h({hasher.hashed[0]})"


async def test_create_user_without_company_or_email_skips_member_and_welcome():
    uc, _repo, _hasher, mailer, limit, add_member, _journal = _create_uc()

    await uc.execute(
        actor_id="pa", email="a@test.com", first_name="A", last_name="B", company_id=None, send_email=False
    )

    assert mailer.welcome == [] and limit.calls == [] and add_member.calls == []


async def test_create_user_welcome_failure_propagates():
    uc, *_ = _create_uc(mailer=_FakeMailer(fail=True))

    with pytest.raises(RuntimeError):
        await uc.execute(
            actor_id="pa", email="a@test.com", first_name="A", last_name="B", company_id=None, send_email=True
        )


async def test_create_user_membership_entity_not_found_rolls_back_and_skips_welcome():
    """#295 (R-ACC-11): empresa inexistente -> la excepcion se propaga, no queda usuario huerfano ni correo."""
    uc, repo, _hasher, mailer, _limit, add_member, journal = _create_uc()

    async def _company_missing(**kwargs):
        raise EntityNotFoundException("Company not found")

    add_member.execute = _company_missing

    with pytest.raises(EntityNotFoundException):
        await uc.execute(
            actor_id="pa", email="new@test.com", first_name="A", last_name="B", company_id="c-x", send_email=True
        )

    assert repo.users == {}
    assert mailer.welcome == []
    assert "welcome" not in journal.events
    assert journal.events == ["check_limit", "add", "rollback"]


async def test_create_user_hard_limit_on_membership_rolls_back_and_skips_welcome():
    """#295 (R-MOD-26): tope duro detectado al añadir la membresia -> ConflictException, sin usuario ni correo."""
    uc, repo, _hasher, mailer, _limit, add_member, journal = _create_uc()

    async def _hard_limit(**kwargs):
        raise ConflictException("limite duro")

    add_member.execute = _hard_limit

    with pytest.raises(ConflictException):
        await uc.execute(
            actor_id="pa", email="new@test.com", first_name="A", last_name="B", company_id="c-1", send_email=True
        )

    assert repo.users == {}
    assert mailer.welcome == []
    assert "rollback" in journal.events


async def test_create_user_with_company_adds_user_without_commit_and_sends_welcome_after_membership():
    """#295 (R-ACC-11): el commit lo hace el guardado de la membresia; el correo sale despues de add_member."""
    uc, repo, _hasher, mailer, _limit, _add_member, journal = _create_uc()

    await uc.execute(
        actor_id="pa", email="new@test.com", first_name="A", last_name="B", company_id="c-1", send_email=True
    )

    assert repo.add_calls == [{"email": "new@test.com", "commit": False}]
    assert journal.events == ["check_limit", "add", "add_member", "welcome"]
    assert mailer.welcome == ["new@test.com"]


async def test_create_user_without_company_commits_user_itself():
    """#295 (R-ACC-11): sin company_id no hay membresia que confirme la transaccion; el alta hace commit."""
    uc, repo, _hasher, _mailer, limit, add_member, _journal = _create_uc()

    await uc.execute(
        actor_id="pa", email="a@test.com", first_name="A", last_name="B", company_id=None, send_email=False
    )

    assert repo.add_calls == [{"email": "a@test.com", "commit": True}]
    assert limit.calls == [] and add_member.calls == []


# --- GetUser ---


async def test_get_user_forbidden_before_not_found():
    uc = GetUserUseCase(_InMemoryUserRepo())

    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(user_id="missing", actor_can_manage=False)


async def test_get_user_not_found_and_found():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))
    uc = GetUserUseCase(repo)

    with pytest.raises(EntityNotFoundException, match="User not found"):
        await uc.execute(user_id="missing", actor_can_manage=True)
    assert (await uc.execute(user_id="u-1", actor_can_manage=True)).id == "u-1"


# --- UpdateUser / SetUserStatus ---


async def test_update_user_audits_status_change_before_save():
    """R-AUD-01: el evento se registra antes de guardar, en la misma unidad de trabajo (sin commit propio)."""
    journal = _Journal()
    repo = _InMemoryUserRepo(journal)
    repo.seed(_user("u-1"))
    audit = _FakeAudit(journal)

    updated = await UpdateUserUseCase(repo, audit).execute(
        actor_id="pa", user_id="u-1", changes={"first_name": "Nuevo", "is_active": False}
    )

    assert updated.first_name == "Nuevo" and updated.is_active is False
    assert journal.events == ["audit", "save"]
    record = audit.records[0]
    assert record["action"] == AuditAction.USER_STATUS_CHANGED
    assert record["old_value"] == {"is_active": True} and record["new_value"] == {"is_active": False}


async def test_update_user_without_status_change_does_not_audit():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))
    audit = _FakeAudit()

    await UpdateUserUseCase(repo, audit).execute(
        actor_id="pa", user_id="u-1", changes={"last_name": "X", "is_active": True}
    )

    assert audit.records == []


async def test_update_user_ignores_none_role_and_email_and_404s():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", email="keep@test.com"))
    uc = UpdateUserUseCase(repo, _FakeAudit())

    updated = await uc.execute(
        actor_id="pa", user_id="u-1", changes={"role": None, "email": None, "is_active": None}
    )
    assert updated.email == "keep@test.com" and updated.role == UserRole.USER

    with pytest.raises(EntityNotFoundException, match="User not found"):
        await uc.execute(actor_id="pa", user_id="missing", changes={})


@pytest.mark.parametrize("role_value", ["admin", UserRole.ADMIN])
async def test_update_user_rejects_granting_platform_admin_role(role_value):
    """R-ACC-65: UpdateUserUseCase rechaza conceder el rol de administrador de plataforma."""
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))
    uc = UpdateUserUseCase(repo, _FakeAudit())

    with pytest.raises(ValidationDomainException):
        await uc.execute(actor_id="pa", user_id="u-1", changes={"role": role_value})

    assert repo.users["u-1"].role == UserRole.USER


async def test_update_user_demotes_other_pa_and_updates_email():
    repo = _InMemoryUserRepo(active_admins=2)
    repo.seed(_user("pa-2", role=UserRole.ADMIN))

    updated = await UpdateUserUseCase(repo, _FakeAudit()).execute(
        actor_id="pa-1", user_id="pa-2", changes={"role": "user", "email": "n@test.com"}
    )

    assert updated.role == UserRole.USER and updated.email == "n@test.com"


async def test_update_user_rejects_duplicate_email_case_insensitively():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", email="first@test.com"))
    repo.seed(_user("u-2", email="Taken@test.com"))

    with pytest.raises(ConflictException, match="Email already registered"):
        await UpdateUserUseCase(repo, _FakeAudit()).execute(
            actor_id="pa", user_id="u-1", changes={"email": " taken@TEST.com "}
        )


async def test_update_user_enforces_platform_admin_invariants():
    """R-ACC-31 y R-ACC-32 desde el caso de uso."""
    repo = _InMemoryUserRepo(active_admins=1)
    repo.seed(_user("pa-1", role=UserRole.ADMIN))
    repo.seed(_user("pa-2", role=UserRole.ADMIN))
    uc = UpdateUserUseCase(repo, _FakeAudit())

    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(actor_id="pa-1", user_id="pa-1", changes={"is_active": False})
    with pytest.raises(ConflictException):
        await uc.execute(actor_id="pa-1", user_id="pa-2", changes={"role": "user"})
    assert repo.users["pa-2"].role == UserRole.ADMIN
    # #237: antes del 409 el recuento bloqueado se repite con el objetivo ya bloqueado.
    assert repo.count_calls == [True, True]


async def test_set_user_status_audits_only_on_change():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))
    audit = _FakeAudit()
    uc = SetUserStatusUseCase(repo, audit)

    await uc.execute(actor_id="pa", user_id="u-1", is_active=True)
    assert audit.records == []

    result = await uc.execute(actor_id="pa", user_id="u-1", is_active=False)
    assert result.is_active is False
    assert [r["action"] for r in audit.records] == [AuditAction.USER_STATUS_CHANGED]


async def test_set_user_status_not_found_and_invariants():
    repo = _InMemoryUserRepo(active_admins=1)
    repo.seed(_user("pa-1", role=UserRole.ADMIN))
    repo.seed(_user("pa-2", role=UserRole.ADMIN))
    uc = SetUserStatusUseCase(repo, _FakeAudit())

    with pytest.raises(EntityNotFoundException, match="User not found"):
        await uc.execute(actor_id="pa-1", user_id="missing", is_active=False)
    with pytest.raises(UnauthorizedDomainActionException):
        await uc.execute(actor_id="pa-1", user_id="pa-1", is_active=False)
    with pytest.raises(ConflictException):
        await uc.execute(actor_id="pa-1", user_id="pa-2", is_active=False)


async def test_update_user_preserves_concurrent_change_no_lost_update():
    """#215: una tx concurrente confirmada entre la lectura inicial y el bloqueo no se pierde."""

    def _concurrent_tx(r: _RacingUserRepo) -> None:
        r.users["pa-2"].is_active = False
        r.users["pa-2"].last_name = "Concurrente"

    repo = _RacingUserRepo(active_admins=2, on_after_unlocked_read=_concurrent_tx)
    repo.seed(_user("pa-2", role=UserRole.ADMIN, first_name="Ana", last_name="Inicial", is_active=True))

    updated = await UpdateUserUseCase(repo, _FakeAudit()).execute(
        actor_id="pa-1", user_id="pa-2", changes={"first_name": "Berta"}
    )

    assert updated.first_name == "Berta"
    assert updated.last_name == "Concurrente"
    assert updated.is_active is False
    assert repo.users["pa-2"].last_name == "Concurrente"
    assert repo.users["pa-2"].is_active is False


async def test_set_user_status_preserves_concurrent_profile_change_no_lost_update():
    """#215: SetUserStatusUseCase no pisa cambios de perfil/email/must_change_password confirmados antes del bloqueo."""

    def _concurrent_tx(r: _RacingUserRepo) -> None:
        r.users["pa-2"].first_name = "Berta"
        r.users["pa-2"].email = "berta@test.com"
        r.users["pa-2"].must_change_password = True

    repo = _RacingUserRepo(active_admins=2, on_after_unlocked_read=_concurrent_tx)
    repo.seed(
        _user(
            "pa-2",
            role=UserRole.ADMIN,
            first_name="Ana",
            email="ana@test.com",
            is_active=True,
            must_change_password=False,
        )
    )

    updated = await SetUserStatusUseCase(repo, _FakeAudit()).execute(
        actor_id="pa-1", user_id="pa-2", is_active=False
    )

    assert updated.is_active is False
    assert updated.first_name == "Berta"
    assert updated.email == "berta@test.com"
    assert updated.must_change_password is True


@pytest.mark.parametrize("mode", ["update", "status"])
async def test_pa_invariant_uses_locked_state_when_target_becomes_last_active_pa(mode):
    """#215: si una tx concurrente activa al PA y lo deja como unico PA activo, la invariante falla con 409."""

    def _concurrent_tx(r: _RacingUserRepo) -> None:
        r.users["pa-2"].is_active = True
        r.active_admins = 1

    repo = _RacingUserRepo(active_admins=1, on_after_unlocked_read=_concurrent_tx)
    repo.seed(_user("pa-2", role=UserRole.ADMIN, is_active=False))
    audit = _FakeAudit()

    with pytest.raises(ConflictException, match="La plataforma no puede quedarse sin administradores"):
        if mode == "update":
            await UpdateUserUseCase(repo, audit).execute(actor_id="pa-1", user_id="pa-2", changes={"role": "user"})
        else:
            await SetUserStatusUseCase(repo, audit).execute(actor_id="pa-1", user_id="pa-2", is_active=False)

    assert repo.users["pa-2"].role == UserRole.ADMIN
    assert repo.users["pa-2"].is_active is True
    assert audit.records == []


async def test_set_user_status_skips_duplicate_audit_when_concurrent_tx_already_deactivated():
    """#215: si otra tx ya desactivo al usuario antes del bloqueo, no se duplica USER_STATUS_CHANGED."""

    def _concurrent_tx(r: _RacingUserRepo) -> None:
        r.users["u-1"].is_active = False

    repo = _RacingUserRepo(on_after_unlocked_read=_concurrent_tx)
    repo.seed(_user("u-1", is_active=True))
    audit = _FakeAudit()

    updated = await SetUserStatusUseCase(repo, audit).execute(actor_id="pa-1", user_id="u-1", is_active=False)

    assert updated.is_active is False
    assert audit.records == []


# --- ResetUserPassword ---


async def test_reset_user_password_marks_change_and_sends_email():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", email="u1@test.com"))
    mailer = _FakeMailer()

    await ResetUserPasswordUseCase(repo, mailer).execute(user_id="u-1")

    assert repo.users["u-1"].must_change_password is True
    assert mailer.resets == ["u1@test.com"]


async def test_reset_user_password_not_found():
    with pytest.raises(EntityNotFoundException, match="User not found"):
        await ResetUserPasswordUseCase(_InMemoryUserRepo(), _FakeMailer()).execute(user_id="missing")


async def test_reset_user_password_mailer_failure_becomes_email_delivery_error(caplog):
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))

    with caplog.at_level(logging.WARNING):
        with pytest.raises(EmailDeliveryException, match="Failed to send email."):
            await ResetUserPasswordUseCase(repo, _FakeMailer(fail=True)).execute(user_id="u-1")

    assert any("u-1" in rec.getMessage() for rec in caplog.records)


# --- ResetUserTwoFactor ---


async def test_reset_two_factor_requires_2fa_enabled():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))
    audit = _FakeAudit()
    store = _FakeFailureStore()

    with pytest.raises(BadRequestException, match="2FA not enabled for this user"):
        await ResetUserTwoFactorUseCase(repo, audit, store).execute(actor_id="pa", user_id="u-1")

    assert audit.records == [] and store.cleared == []


async def test_reset_two_factor_not_found():
    uc = ResetUserTwoFactorUseCase(_InMemoryUserRepo(), _FakeAudit(), _FakeFailureStore())

    with pytest.raises(EntityNotFoundException, match="User not found"):
        await uc.execute(actor_id="pa", user_id="missing")


@pytest.mark.parametrize("flags", [{"is_2fa_enabled": True}, {"has_otp_secret": True}])
async def test_reset_two_factor_audits_before_disable_and_clears_failures(flags):
    """R-AUD-01: el evento 2fa_reset se anade antes del cambio, dentro de la misma transaccion."""
    journal = _Journal()
    repo = _InMemoryUserRepo(journal)
    repo.seed(_user("u-1", email="u1@test.com", **flags))
    audit = _FakeAudit(journal)
    store = _FakeFailureStore(journal)

    await ResetUserTwoFactorUseCase(repo, audit, store).execute(actor_id="pa", user_id="u-1")

    assert journal.events == ["audit", "disable_two_factor", "clear"]
    record = audit.records[0]
    assert record["action"] == AuditAction.TWO_FA_RESET
    assert record["target_user_id"] == "u-1" and record["actor_id"] == "pa"
    assert record["extra"] == {"target_email": "u1@test.com"}
    assert store.cleared == ["u-1"]


# --- UpdateMyProfile / ChangeMyPassword ---


async def test_update_my_profile_discards_none_names():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", first_name="Ana", last_name="Lopez"))

    updated = await UpdateMyProfileUseCase(repo).execute(
        user_id="u-1", changes={"first_name": None, "last_name": "Perez"}
    )

    assert updated.first_name == "Ana" and updated.last_name == "Perez"


async def test_update_my_profile_ignores_non_profile_fields():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"))

    updated = await UpdateMyProfileUseCase(repo).execute(
        user_id="u-1", changes={"first_name": "N", "role": "admin", "is_active": False}
    )

    assert updated.role == UserRole.USER and updated.is_active is True and updated.first_name == "N"


async def test_change_my_password_rejects_wrong_current_password():
    current_password = secrets.token_urlsafe()
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1"), password_hash=f"h({current_password})")

    with pytest.raises(BadRequestException, match="Incorrect current password"):
        await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
            user_id="u-1", current_password=secrets.token_urlsafe(), new_password=NEW_PASSWORD
        )

    assert repo.hashes["u-1"] == f"h({current_password})"


async def test_change_my_password_updates_hash_and_clears_must_change():
    current_password = secrets.token_urlsafe()
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", must_change_password=True), password_hash=f"h({current_password})")

    await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
        user_id="u-1", current_password=current_password, new_password=NEW_PASSWORD
    )

    assert repo.hashes["u-1"] == f"h({NEW_PASSWORD})"
    assert repo.password_flags["u-1"] is False


async def test_change_my_password_forwards_keep_refresh_token_hash():
    repo = _InMemoryUserRepo()
    current = secrets.token_urlsafe(12)
    new = secrets.token_urlsafe(12)
    keep_hash = secrets.token_hex(32)
    repo.seed(_user("u-1", must_change_password=True), password_hash=f"h({current})")

    await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
        user_id="u-1",
        current_password=current,
        new_password=new,
        keep_refresh_token_hash=keep_hash,
    )

    assert repo.set_password_calls == [
        {
            "user_id": "u-1",
            "hashed_password": f"h({new})",
            "must_change_password": False,
            "keep_refresh_token_hash": keep_hash,
        }
    ]


async def test_change_my_password_defaults_keep_refresh_token_hash_to_none():
    repo = _InMemoryUserRepo()
    current = secrets.token_urlsafe(12)
    new = secrets.token_urlsafe(12)
    repo.seed(_user("u-1"), password_hash=f"h({current})")

    await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
        user_id="u-1",
        current_password=current,
        new_password=new,
    )

    assert len(repo.set_password_calls) == 1
    assert repo.set_password_calls[0]["keep_refresh_token_hash"] is None


async def test_change_my_password_wrong_current_does_not_call_set_password():
    repo = _InMemoryUserRepo()
    current = secrets.token_urlsafe(12)
    wrong = secrets.token_urlsafe(12)
    new = secrets.token_urlsafe(12)
    keep_hash = secrets.token_hex(32)
    repo.seed(_user("u-1"), password_hash=f"h({current})")

    with pytest.raises(BadRequestException, match="Incorrect current password"):
        await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
            user_id="u-1",
            current_password=wrong,
            new_password=new,
            keep_refresh_token_hash=keep_hash,
        )

    assert repo.set_password_calls == []


async def test_change_my_password_rejects_empty_current_when_has_password():
    current = secrets.token_urlsafe(12)
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", has_password=True), password_hash=f"h({current})")

    with pytest.raises(BadRequestException, match="Incorrect current password"):
        await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
            user_id="u-1", current_password="", new_password=NEW_PASSWORD
        )

    assert repo.set_password_calls == []


async def test_change_my_password_rejects_user_without_password():
    current = secrets.token_urlsafe(12)
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-google", has_password=False), password_hash=f"h({current})")

    with pytest.raises(BadRequestException, match="Confirm by email"):
        await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
            user_id="u-google", current_password="", new_password=NEW_PASSWORD
        )

    with pytest.raises(BadRequestException, match="Confirm by email"):
        await ChangeMyPasswordUseCase(repo, _FakeHasher()).execute(
            user_id="u-google", current_password=current, new_password=NEW_PASSWORD
        )

    assert repo.set_password_calls == []


# --- RequestFirstPasswordSetup ---


async def test_request_first_password_setup_sends_email_and_enforces_rate_limit():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-google", email="Google@Test.com", has_password=False))
    mailer = _FakeMailer()
    limiter = _FakeRateLimiter()

    await RequestFirstPasswordSetupUseCase(repo, mailer, limiter).execute(user_id="u-google")

    assert mailer.setups == ["Google@Test.com"]
    assert len(limiter.hits) == 1
    key, limit, window = limiter.hits[0]
    assert key.startswith("abuse:password_setup:email:")
    assert "google@test.com" not in key.lower()
    assert limit == 3 and window == 3600


async def test_request_first_password_setup_rejects_when_user_already_has_password():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-1", has_password=True))
    mailer = _FakeMailer()
    limiter = _FakeRateLimiter()

    with pytest.raises(BadRequestException, match="already has a password"):
        await RequestFirstPasswordSetupUseCase(repo, mailer, limiter).execute(user_id="u-1")

    assert mailer.setups == []
    assert limiter.hits == []


async def test_request_first_password_setup_unknown_user_raises_not_found():
    repo = _InMemoryUserRepo()
    mailer = _FakeMailer()
    limiter = _FakeRateLimiter()

    with pytest.raises(EntityNotFoundException):
        await RequestFirstPasswordSetupUseCase(repo, mailer, limiter).execute(user_id="missing")

    assert mailer.setups == []


async def test_request_first_password_setup_rate_limit_blocks_without_sending():
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-google", has_password=False))
    mailer = _FakeMailer()
    limiter = _FakeRateLimiter(error=RateLimitExceededException("limit", retry_after=120))

    with pytest.raises(RateLimitExceededException):
        await RequestFirstPasswordSetupUseCase(repo, mailer, limiter).execute(user_id="u-google")

    assert mailer.setups == []


async def test_request_first_password_setup_mailer_error_logs_only_user_id(caplog):
    repo = _InMemoryUserRepo()
    repo.seed(_user("u-google", email="secreto@test.com", has_password=False))
    mailer = _FakeMailer(fail=True)
    limiter = _FakeRateLimiter()

    with caplog.at_level(logging.WARNING), pytest.raises(EmailDeliveryException, match="Failed to send email."):
        await RequestFirstPasswordSetupUseCase(repo, mailer, limiter).execute(user_id="u-google")

    assert "u-google" in caplog.text
    assert "secreto@test.com" not in caplog.text
