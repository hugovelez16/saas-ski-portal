"""Pruebas unitarias y de repositorio para los casos de uso de membresias (#196)."""

import uuid

import pytest
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.application.use_cases.check_member_limit import CheckMemberLimitUseCase
from src.membership.application.use_cases.get_active_membership import GetActiveMembershipUseCase
from src.membership.application.use_cases.get_user_membership_flags import GetUserMembershipFlagsUseCase
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.shared.domain.domain_exceptions import ConflictException

from tests.factories import make_company, make_member, make_user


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
        return len(self.companies)

    async def save(self, company: Company):
        self.companies[company.id] = company
        return company

    async def delete(self, company_id: str):
        self.companies.pop(company_id, None)

    async def count_dependencies(self, company_id: str):
        return {}

    async def count_work_logs_by_types(self, company_id: str, shift_types: list[str]):
        return {}

    async def count_member_rates_by_types(self, company_id: str, shift_types: list[str]):
        return {}

    async def remove_shift_types_from_rates(self, company_id: str, shift_types: list[str]):
        return None


class _InMemoryMemberRepo(CompanyMemberRepositoryPort):
    async def release_locks(self) -> None:
        """Sin transaccion real que cerrar: no hace nada."""

    def __init__(self):
        self.members: dict[tuple[str, str], CompanyMember] = {}

    async def get_membership(self, user_id: str, company_id: str, *, for_update: bool = False):
        return self.members.get((user_id, company_id))

    async def get_active_membership(self, user_id: str, company_id: str):
        member = self.members.get((user_id, company_id))
        return member if member is not None and member.is_active else None

    async def list_members_by_company(self, company_id: str, is_active=None):
        return [
            m
            for (u, c), m in self.members.items()
            if c == company_id and (is_active is None or m.is_active == is_active)
        ]

    async def list_companies_by_user(self, user_id: str, is_active=None):
        return [
            m
            for (u, c), m in self.members.items()
            if u == user_id and (is_active is None or m.is_active == is_active)
        ]

    async def list_manager_company_ids(self, user_id: str):
        return {c for (u, c), m in self.members.items() if u == user_id and m.is_active and m.is_manager}

    async def save(self, member: CompanyMember):
        self.members[(member.user_id, member.company_id)] = member
        return member

    async def delete(self, user_id: str, company_id: str):
        self.members.pop((user_id, company_id), None)

    async def reorder(self, company_id: str, user_ids: list[str]):
        return None

    async def count_work_logs(self, user_id: str, company_id: str):
        return 0


class _BrokenCrossTenantRepo(_InMemoryMemberRepo):
    def __init__(self, leaked_member: CompanyMember):
        super().__init__()
        self.leaked_member = leaked_member

    async def get_active_membership(self, user_id: str, company_id: str):
        return self.leaked_member


async def test_get_active_membership_enforces_multitenant_isolation():
    """R-ACC-61: un miembro activo de empresa A consultando empresa B recibe None igual que un no miembro."""
    repo = _InMemoryMemberRepo()
    await repo.save(CompanyMember(user_id="u1", company_id="c-a", role=CompanyRole.MANAGER, is_active=True))
    await repo.save(CompanyMember(user_id="u1", company_id="c-inactive", role=CompanyRole.WORKER, is_active=False))
    uc = GetActiveMembershipUseCase(repo)

    own = await uc.execute(user_id="u1", company_id="c-a")
    other_company = await uc.execute(user_id="u1", company_id="c-b")
    inactive = await uc.execute(user_id="u1", company_id="c-inactive")
    outsider = await uc.execute(user_id="outsider", company_id="c-a")

    assert own is not None and own.company_id == "c-a"
    assert other_company is None
    assert inactive is None
    assert outsider is None
    assert other_company == outsider


async def test_get_active_membership_rejects_mismatched_or_inactive_from_repo():
    leaked_other_company = CompanyMember(user_id="u1", company_id="c-a", role=CompanyRole.WORKER, is_active=True)
    leaked_inactive = CompanyMember(user_id="u1", company_id="c-b", role=CompanyRole.WORKER, is_active=False)

    assert await GetActiveMembershipUseCase(_BrokenCrossTenantRepo(leaked_other_company)).execute(
        user_id="u1", company_id="c-b"
    ) is None
    assert await GetActiveMembershipUseCase(_BrokenCrossTenantRepo(leaked_inactive)).execute(
        user_id="u1", company_id="c-b"
    ) is None


async def test_get_user_membership_flags_computes_manager_and_active_worker():
    repo = _InMemoryMemberRepo()
    uc = GetUserMembershipFlagsUseCase(repo)

    empty = await uc.execute(user_id="u1")
    assert empty.is_manager is False and empty.is_active_worker is False

    await repo.save(CompanyMember(user_id="u1", company_id="c-1", role=CompanyRole.MANAGER, is_active=False))
    await repo.save(CompanyMember(user_id="u1", company_id="c-2", role=CompanyRole.WORKER, is_active=True))
    worker_only = await uc.execute(user_id="u1")
    assert worker_only.is_manager is False and worker_only.is_active_worker is True

    await repo.save(CompanyMember(user_id="u1", company_id="c-3", role=CompanyRole.MANAGER, is_active=True))
    manager_flags = await uc.execute(user_id="u1")
    assert manager_flags.is_manager is True and manager_flags.is_active_worker is True


async def test_check_member_limit_respects_plan_limits_and_company_isolation():
    company_repo = _InMemoryCompanyRepo()
    member_repo = _InMemoryMemberRepo()
    await company_repo.save(
        Company(
            id="c-1",
            name="Escuela 1",
            platform_settings={"plan": "personalizado", "limits": {"max_monitors": 1, "max_managers": 1}},
        )
    )
    # Miembros en otra empresa e inactivos en c-1 no deben contar contra los limites de c-1
    await member_repo.save(CompanyMember(user_id="u-other", company_id="c-2", role=CompanyRole.WORKER, is_active=True))
    await member_repo.save(CompanyMember(user_id="u-off", company_id="c-1", role=CompanyRole.WORKER, is_active=False))

    uc = CheckMemberLimitUseCase(company_repo, member_repo)
    await uc.execute(company_id="c-1", target_role=CompanyRole.WORKER)
    await uc.execute(company_id=str(uuid.uuid4()), target_role=CompanyRole.WORKER)

    await member_repo.save(CompanyMember(user_id="u-1", company_id="c-1", role=CompanyRole.WORKER, is_active=True))
    with pytest.raises(ConflictException):
        await uc.execute(company_id="c-1", target_role=CompanyRole.WORKER)

    await member_repo.save(CompanyMember(user_id="u-m1", company_id="c-1", role=CompanyRole.MANAGER, is_active=True))
    with pytest.raises(ConflictException):
        await uc.execute(company_id="c-1", target_role=CompanyRole.MANAGER)


async def test_sqlalchemy_member_repo_new_read_methods(db):
    company_active = make_company(db, is_active=True)
    company_suspended = make_company(db, is_active=False)
    company_other = make_company(db, is_active=True)
    user = make_user(db)
    other_user = make_user(db)

    make_member(db, user, company_active, role="manager", is_active=True)
    make_member(db, user, company_suspended, role="manager", is_active=True)
    make_member(db, user, company_other, role="worker", is_active=False)
    make_member(db, other_user, company_other, role="manager", is_active=True)

    repo = SqlAlchemyCompanyMemberRepository(db)

    active_m = await repo.get_active_membership(str(user.id), str(company_active.id))
    inactive_m = await repo.get_active_membership(str(user.id), str(company_other.id))
    assert active_m is not None and active_m.company_id == str(company_active.id)
    assert inactive_m is None

    active_list = await repo.list_companies_by_user(str(user.id), is_active=True)
    inactive_list = await repo.list_companies_by_user(str(user.id), is_active=False)
    assert {m.company_id for m in active_list} == {str(company_active.id), str(company_suspended.id)}
    assert {m.company_id for m in inactive_list} == {str(company_other.id)}

    manager_cids = await repo.list_manager_company_ids(str(user.id))
    assert manager_cids == {str(company_active.id)}
