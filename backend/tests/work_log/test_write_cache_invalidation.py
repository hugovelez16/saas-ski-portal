"""
Invalidacion de la cache de dashboard en las escrituras de turnos (#231).

Alta, alta masiva, edicion (simple y de grupo) y borrado invalidan una vez la cache de la empresa tras
confirmar. La vista previa no invalida. El adaptador Redis no propaga excepciones.
"""

import inspect
import uuid
from datetime import date, time

import pytest
import redis_config
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.shared.domain.domain_exceptions import InactiveMembershipException
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.application.use_cases.create_work_log_bulk import CreateWorkLogBulkUseCase
from src.work_log.application.use_cases.delete_work_log import DeleteWorkLogUseCase
from src.work_log.application.use_cases.preview_work_log_recalculation import PreviewWorkLogRecalculationUseCase
from src.work_log.application.use_cases.update_work_log import UpdateWorkLogUseCase
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

from tests.factories import make_company, make_member, make_user, make_work_log

RATES = {"particular": {"base_rate": 20}}


class CountingDashboardCache(DashboardCachePort):
    """Puerto falso que registra cada invalidacion recibida."""

    def __init__(self):
        self.calls: list[str] = []

    def invalidate_company(self, company_id: str) -> None:
        self.calls.append(company_id)


def _repos(db) -> dict:
    return {
        "work_log_repo": SqlAlchemyWorkLogRepository(db),
        "company_repo": SqlAlchemyCompanyRepository(db),
        "member_repo": SqlAlchemyCompanyMemberRepository(db),
        "user_repo": SqlAlchemyUserRepository(db),
    }


def _create_data(company, user, **extra) -> dict:
    data = {
        "type": "particular",
        "start_date": date(2026, 1, 10),
        "end_date": date(2026, 1, 10),
        "start_time": time(9, 0),
        "end_time": time(11, 0),
        "duration": None,
        "extra_data": {},
        "description": None,
        "company_id": str(company.id),
        "user_id": str(user.id),
    }
    data.update(extra)
    return data


def _company_with_member(db):
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config=RATES)
    return company, user


@pytest.mark.asyncio
async def test_create_invalidates_company_cache_once(db):
    # Aplicacion (#231): el alta invalida la cache de la empresa tras confirmar
    company, user = _company_with_member(db)
    cache = CountingDashboardCache()
    use_case = CreateWorkLogUseCase(**_repos(db), cache=cache)

    await use_case.execute(data=_create_data(company, user))

    assert cache.calls == [str(company.id)]


@pytest.mark.asyncio
async def test_bulk_create_invalidates_company_cache_once(db):
    # Aplicacion (#231): el alta masiva invalida la cache de la empresa una sola vez
    company, user = _company_with_member(db)
    other = make_user(db)
    make_member(db, other, company, rates_config=RATES)
    cache = CountingDashboardCache()
    data = _create_data(company, user, user_ids=[str(user.id), str(other.id)])
    data.pop("user_id")
    use_case = CreateWorkLogBulkUseCase(**_repos(db), cache=cache)

    await use_case.execute(data=data)

    assert cache.calls == [str(company.id)]


@pytest.mark.asyncio
async def test_update_invalidates_company_cache_once(db):
    # Aplicacion (#231): la edicion simple invalida la cache de la empresa tras confirmar
    company, user = _company_with_member(db)
    log = make_work_log(db, user, company)
    cache = CountingDashboardCache()
    use_case = UpdateWorkLogUseCase(**_repos(db), cache=cache)

    await use_case.execute(
        work_log_id=str(log.id),
        company_id=str(company.id),
        changes={"description": "editado"},
        apply_to_group=False,
        recalculate_with_current_rates=False,
    )

    assert cache.calls == [str(company.id)]


@pytest.mark.asyncio
async def test_group_update_invalidates_company_cache_once(db):
    # Aplicacion (#231) y R-TUR-06: la edicion de grupo invalida la cache de la empresa una sola vez
    company, user = _company_with_member(db)
    group_id = str(uuid.uuid4())
    log = make_work_log(db, user, company, extra_data={"group_id": group_id})
    make_work_log(db, user, company, start_date=date(2026, 1, 11), extra_data={"group_id": group_id})
    cache = CountingDashboardCache()
    use_case = UpdateWorkLogUseCase(**_repos(db), cache=cache)

    await use_case.execute(
        work_log_id=str(log.id),
        company_id=str(company.id),
        changes={"description": "grupo"},
        apply_to_group=True,
        recalculate_with_current_rates=False,
    )

    assert cache.calls == [str(company.id)]


@pytest.mark.asyncio
async def test_delete_invalidates_company_cache_once(db):
    # Aplicacion (#231): el borrado invalida la cache de la empresa tras confirmar
    company, user = _company_with_member(db)
    log = make_work_log(db, user, company)
    cache = CountingDashboardCache()
    use_case = DeleteWorkLogUseCase(work_log_repo=SqlAlchemyWorkLogRepository(db), cache=cache)

    await use_case.execute(work_log_id=str(log.id), company_id=str(company.id))

    assert cache.calls == [str(company.id)]


def test_preview_use_case_has_no_cache_dependency():
    # Aplicacion (#231): la vista previa no escribe, por lo que no recibe la cache ni invalida nada
    parameters = inspect.signature(PreviewWorkLogRecalculationUseCase).parameters

    assert "cache" not in parameters


@pytest.mark.asyncio
async def test_rejected_create_does_not_invalidate_cache(db):
    # Aplicacion (#231): la invalidacion va tras confirmar; una alta rechazada por membresia no invalida
    company = make_company(db)
    user = make_user(db)
    cache = CountingDashboardCache()
    use_case = CreateWorkLogUseCase(**_repos(db), cache=cache)

    with pytest.raises(InactiveMembershipException):
        await use_case.execute(data=_create_data(company, user))

    assert cache.calls == []


def test_redis_adapter_builds_expected_pattern_and_does_not_propagate(monkeypatch):
    # Aplicacion (#231): el adaptador Redis borra el patron de la empresa y captura cualquier error
    company_id = str(uuid.uuid4())
    patterns: list[str] = []

    def _failing_delete_pattern(pattern: str) -> int:
        patterns.append(pattern)
        raise RuntimeError("redis caido")

    monkeypatch.setattr(redis_config.redis_manager, "delete_pattern", _failing_delete_pattern)

    RedisDashboardCache().invalidate_company(company_id)

    assert patterns == [f"dashboard_summary:{company_id}:*"]
