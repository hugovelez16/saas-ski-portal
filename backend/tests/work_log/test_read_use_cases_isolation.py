"""
Aislamiento entre empresas, filtros y orden de los casos de uso de lectura de turnos (#232).

Usa la sesion `db` y SqlAlchemyWorkLogQueryRepository real. El resumen de facturacion requiere
PostgreSQL (funcion get_billing_summary) y se marca `postgres`.
"""

from datetime import date, time
from types import SimpleNamespace

import pytest
from src.work_log.application.use_cases.get_billing_summary import GetBillingSummaryUseCase
from src.work_log.application.use_cases.get_daily_report import GetDailyReportUseCase
from src.work_log.application.use_cases.get_work_log_report import GetWorkLogReportUseCase
from src.work_log.application.use_cases.get_work_log_summary import GetWorkLogSummaryUseCase
from src.work_log.application.use_cases.list_work_logs import ListWorkLogsUseCase
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.infrastructure.work_log_query_repository import SqlAlchemyWorkLogQueryRepository

from tests.factories import make_company, make_member, make_user, make_work_log

DAY = date(2026, 6, 10)
NEXT_DAY = date(2026, 6, 11)


class EmptyCache(WorkLogSummaryCachePort):
    """Cache falsa vacia: nunca acierta y descarta las escrituras."""

    def get(self, key: str) -> str | None:
        return None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        return None


def _ids(logs) -> set[str]:
    return {str(log.id) for log in logs}


@pytest.fixture
def mundo(db):
    """Dos empresas activas (A y B) y una suspendida (C) con un turno cada una el mismo dia."""
    a = make_company(db)
    b = make_company(db)
    c = make_company(db, is_active=False)
    ua1, ua2, ub, uc = make_user(db), make_user(db), make_user(db), make_user(db)
    make_member(db, ua1, a, role="worker")
    make_member(db, ua2, a, role="worker")
    make_member(db, ub, b, role="worker")
    make_member(db, uc, c, role="worker")
    la1 = make_work_log(db, ua1, a, start_date=DAY, start_time=time(9, 0), end_time=time(11, 0))
    la2 = make_work_log(db, ua2, a, start_date=DAY, start_time=time(12, 0), end_time=time(14, 0))
    lb = make_work_log(db, ub, b, start_date=DAY, start_time=time(9, 0), end_time=time(11, 0))
    lc = make_work_log(db, uc, c, start_date=DAY, start_time=time(9, 0), end_time=time(11, 0))
    return SimpleNamespace(a=a, b=b, c=c, ua1=ua1, ua2=ua2, ub=ub, uc=uc, la1=la1, la2=la2, lb=lb, lc=lc)


def _filter(company_id=None, **extra) -> WorkLogFilter:
    return WorkLogFilter(company_id=company_id, start_date=DAY, end_date=DAY, **extra)


@pytest.mark.asyncio
async def test_list_nunca_devuelve_turnos_de_otra_empresa(db, mundo):
    # R-ACC-61 / aislamiento (#232): la lista de una empresa solo trae sus turnos
    repo = SqlAlchemyWorkLogQueryRepository(db)

    items, total = await ListWorkLogsUseCase(query=repo).execute(_filter(str(mundo.a.id)), 0, 100)

    assert _ids(items) == {str(mundo.la1.id), str(mundo.la2.id)}
    assert total == 2


@pytest.mark.asyncio
async def test_summary_nunca_cuenta_turnos_de_otra_empresa(db, mundo):
    # R-ACC-61 / aislamiento (#232): el resumen de A cuenta solo sus turnos
    repo = SqlAlchemyWorkLogQueryRepository(db)
    use_case = GetWorkLogSummaryUseCase(query=repo, cache=EmptyCache())

    result_a = await use_case.execute(_filter(str(mundo.a.id)))
    result_b = await use_case.execute(_filter(str(mundo.b.id)))

    assert result_a["totals"]["logs_count"] == 2
    assert result_b["totals"]["logs_count"] == 1
    assert {row["user_id"] for row in result_a["by_user"]} == {str(mundo.ua1.id), str(mundo.ua2.id)}


@pytest.mark.asyncio
async def test_report_nunca_devuelve_turnos_de_otra_empresa(db, mundo):
    # R-ACC-61 / aislamiento (#232): el informe de A no incluye logs ni totales de B
    repo = SqlAlchemyWorkLogQueryRepository(db)
    summary = GetWorkLogSummaryUseCase(query=repo, cache=EmptyCache())
    use_case = GetWorkLogReportUseCase(query=repo, summary_use_case=summary)

    items, total, report_summary = await use_case.execute(_filter(str(mundo.a.id)), 0, 100, True)

    assert _ids(items) == {str(mundo.la1.id), str(mundo.la2.id)}
    assert total == 2
    assert report_summary["totals"]["logs_count"] == 2


@pytest.mark.asyncio
async def test_daily_report_nunca_devuelve_turnos_de_otra_empresa(db, mundo):
    # R-ACC-61 / aislamiento (#232): el parte diario de A no muestra miembros ni turnos de B
    repo = SqlAlchemyWorkLogQueryRepository(db)

    report = await GetDailyReportUseCase(query=repo).execute(str(mundo.a.id), DAY)

    assert _ids(report.logs) == {str(mundo.la1.id), str(mundo.la2.id)}
    assert str(mundo.ub.id) not in {m.user_id for m in report.members}


@pytest.mark.asyncio
async def test_filtro_por_user_id(db, mundo):
    # R-ACC-61 (#232): el filtro por usuario devuelve solo los turnos de ese usuario
    repo = SqlAlchemyWorkLogQueryRepository(db)
    f = _filter(str(mundo.a.id), user_id=str(mundo.ua1.id))

    items, total = await ListWorkLogsUseCase(query=repo).execute(f, 0, 100)

    assert _ids(items) == {str(mundo.la1.id)}
    assert total == 1


@pytest.mark.asyncio
async def test_only_active_companies_excluye_empresa_suspendida(db, mundo):
    # Aplicacion (#232): con only_active_companies los turnos de empresas suspendidas no aparecen
    repo = SqlAlchemyWorkLogQueryRepository(db)
    f = WorkLogFilter(start_date=DAY, end_date=DAY, only_active_companies=True)

    items, _ = await ListWorkLogsUseCase(query=repo).execute(f, 0, 100)

    ids = _ids(items)
    assert str(mundo.lc.id) not in ids
    assert {str(mundo.la1.id), str(mundo.la2.id), str(mundo.lb.id)} <= ids


@pytest.mark.asyncio
async def test_orden_de_list_start_date_start_time_id_descendentes(db, mundo):
    # Aplicacion (#232): list ordena por start_date desc, start_time desc, id desc
    repo = SqlAlchemyWorkLogQueryRepository(db)
    antes = make_work_log(db, mundo.ua1, mundo.a, start_date=NEXT_DAY, start_time=time(8, 0), end_time=time(9, 0))
    mismo_inicio_1 = make_work_log(db, mundo.ua1, mundo.a, start_date=DAY, start_time=time(15, 0), end_time=time(16, 0))
    mismo_inicio_2 = make_work_log(db, mundo.ua2, mundo.a, start_date=DAY, start_time=time(15, 0), end_time=time(16, 0))
    f = WorkLogFilter(company_id=str(mundo.a.id), start_date=DAY, end_date=NEXT_DAY)

    items, _ = await ListWorkLogsUseCase(query=repo).execute(f, 0, 100)

    esperado = [antes, *sorted([mismo_inicio_1, mismo_inicio_2], key=lambda x: str(x.id), reverse=True)]
    esperado += [mundo.la2, mundo.la1]
    assert [str(log.id) for log in items] == [str(log.id) for log in esperado]


@pytest.mark.asyncio
async def test_list_for_day_ordena_por_start_time_ascendente(db, mundo):
    # Aplicacion (#232): list_for_day devuelve los turnos del dia por hora de inicio ascendente
    repo = SqlAlchemyWorkLogQueryRepository(db)
    make_work_log(db, mundo.ua1, mundo.a, start_date=DAY, start_time=time(7, 0), end_time=time(8, 0))

    logs = await repo.list_for_day(str(mundo.a.id), DAY)

    assert [log.start_time for log in logs] == [time(7, 0), time(9, 0), time(12, 0)]


@pytest.mark.asyncio
async def test_turno_que_cruza_medianoche_aparece_en_ambos_dias(db, mundo):
    # Aplicacion (#232): un turno de 22:00 a 02:00 aparece en el parte del dia de inicio y del siguiente
    repo = SqlAlchemyWorkLogQueryRepository(db)
    nocturno = make_work_log(
        db, mundo.ua1, mundo.a, start_date=DAY, end_date=NEXT_DAY, start_time=time(22, 0), end_time=time(2, 0)
    )

    parte_dia = await GetDailyReportUseCase(query=repo).execute(str(mundo.a.id), DAY)
    parte_siguiente = await GetDailyReportUseCase(query=repo).execute(str(mundo.a.id), NEXT_DAY)

    assert str(nocturno.id) in _ids(parte_dia.logs)
    assert str(nocturno.id) in _ids(parte_siguiente.logs)


@pytest.mark.asyncio
async def test_parte_diario_incluye_inactivos_solo_si_tienen_turno(db, mundo):
    # Aplicacion (#232): miembros inactivos entran en el parte solo si tienen turno ese dia
    repo = SqlAlchemyWorkLogQueryRepository(db)
    inactivo_sin_turno = make_user(db)
    make_member(db, inactivo_sin_turno, mundo.a, role="worker", is_active=False)
    inactivo_con_turno = make_user(db)
    make_member(db, inactivo_con_turno, mundo.a, role="worker", is_active=False)
    make_work_log(db, inactivo_con_turno, mundo.a, start_date=DAY, start_time=time(10, 0), end_time=time(11, 0))

    report = await GetDailyReportUseCase(query=repo).execute(str(mundo.a.id), DAY)

    miembros = {m.user_id for m in report.members}
    assert str(inactivo_con_turno.id) in miembros
    assert str(inactivo_sin_turno.id) not in miembros
    assert {str(mundo.ua1.id), str(mundo.ua2.id)} <= miembros


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_billing_summary_aislado_por_empresa(db, mundo):
    # R-ACC-61 (#232): el resumen de facturacion de A solo incluye usuarios de A (requiere PostgreSQL)
    repo = SqlAlchemyWorkLogQueryRepository(db)

    rows = await GetBillingSummaryUseCase(query=repo).execute(str(mundo.a.id), DAY, DAY)

    usuarios = {str(row.user_id) for row in rows}
    assert usuarios
    assert usuarios <= {str(mundo.ua1.id), str(mundo.ua2.id)}
    assert str(mundo.ub.id) not in usuarios
