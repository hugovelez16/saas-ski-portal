"""
Invalidacion de la cache del dashboard desde las escrituras de turnos (#233, #231) con la BD de prueba.

El alta de un turno borra el resumen del dashboard y el resumen de turnos (`dashboard_summary:{cid}:wls:...`)
de la empresa, y no toca las claves de otra empresa. Puerto de cache falso sobre dict.
"""

from datetime import date, time

import pytest
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.application.use_cases.get_dashboard_summary import (
    GetDashboardSummaryUseCase,
    dashboard_cache_key,
)
from src.work_log.application.use_cases.get_work_log_summary import GetWorkLogSummaryUseCase
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.infrastructure.dashboard_query_repository import SqlAlchemyDashboardQueryRepository
from src.work_log.infrastructure.work_log_query_repository import SqlAlchemyWorkLogQueryRepository
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

from tests.factories import make_company, make_member, make_user

START = date(2026, 7, 1)
END = date(2026, 7, 31)
DIA = date(2026, 7, 10)
RATES = {"particular": {"base_rate": 20}}


class DictCache(DashboardCachePort, WorkLogSummaryCachePort):
    """Cache en memoria: el puerto de invalidacion borra el prefijo de la empresa, como el adaptador Redis."""

    def __init__(self):
        self.store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.store[key] = value

    def invalidate_company(self, company_id: str) -> None:
        for clave in [k for k in self.store if k.startswith(f"dashboard_summary:{company_id}:")]:
            del self.store[clave]


def _empresa_con_miembro(db):
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config=RATES)
    return company, user


def _alta(company, user) -> dict:
    return {
        "type": "particular",
        "start_date": DIA,
        "end_date": DIA,
        "start_time": time(9, 0),
        "end_time": time(11, 0),
        "duration": None,
        "extra_data": {},
        "description": None,
        "company_id": str(company.id),
        "user_id": str(user.id),
    }


@pytest.mark.asyncio
async def test_alta_de_turno_invalida_resumen_y_wls_de_la_empresa(db):
    # Aplicacion (#233) y #231: el alta borra el resumen del dashboard y el resumen de turnos de la empresa
    empresa, usuario = _empresa_con_miembro(db)
    otra, _ = _empresa_con_miembro(db)
    cache = DictCache()
    eid, oid = str(empresa.id), str(otra.id)
    dashboard_query = SqlAlchemyDashboardQueryRepository(db)
    await GetDashboardSummaryUseCase(query=dashboard_query, cache=cache).execute(eid, START, END)
    await GetWorkLogSummaryUseCase(query=SqlAlchemyWorkLogQueryRepository(db), cache=cache).execute(
        WorkLogFilter(company_id=eid, start_date=START, end_date=END)
    )
    await GetDashboardSummaryUseCase(query=dashboard_query, cache=cache).execute(oid, START, END)
    assert dashboard_cache_key(eid, START, END) in cache.store
    assert any(k.startswith(f"dashboard_summary:{eid}:wls:") for k in cache.store)

    repos = {
        "work_log_repo": SqlAlchemyWorkLogRepository(db),
        "company_repo": SqlAlchemyCompanyRepository(db),
        "member_repo": SqlAlchemyCompanyMemberRepository(db),
        "user_repo": SqlAlchemyUserRepository(db),
    }
    await CreateWorkLogUseCase(**repos, cache=cache).execute(data=_alta(empresa, usuario))

    assert dashboard_cache_key(eid, START, END) not in cache.store
    assert not any(k.startswith(f"dashboard_summary:{eid}:") for k in cache.store)
    assert dashboard_cache_key(oid, START, END) in cache.store
