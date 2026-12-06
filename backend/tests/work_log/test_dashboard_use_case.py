"""
Caso de uso del dashboard del manager (#233): cache del resumen con puertos falsos, errores de cache no
propagados, empresa inexistente y aislamiento por empresa en la clave. La invalidacion desde las escrituras
de turnos esta en test_dashboard_invalidation.py.
"""

import json
import uuid
from datetime import date

import pytest
from src.work_log.application.use_cases.get_dashboard_summary import (
    DASHBOARD_SUMMARY_CACHE_TTL,
    GetDashboardSummaryUseCase,
    dashboard_cache_key,
)
from src.work_log.domain.ports.dashboard_query_port import DashboardQueryPort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.value_objects.dashboard_read_models import (
    DashboardCompanyRow,
    DashboardLogRow,
    DashboardMemberRow,
)

START = date(2026, 7, 1)
END = date(2026, 7, 31)
DIA = date(2026, 7, 10)
CLAVES_RESUMEN = {
    "company_id",
    "company_name",
    "start_date",
    "end_date",
    "period_metrics",
    "today_metrics",
    "type_breakdown",
    "daily_breakdown",
    "workers_summary",
}


class FakeDashboardQuery(DashboardQueryPort):
    """Puerto de consulta espia: registra cada llamada y sirve datos fijos por empresa."""

    def __init__(self, companies: dict, members: dict, logs: dict):
        self._companies = companies
        self._members = members
        self._logs = logs
        self.calls: list[str] = []

    async def company(self, company_id: str):
        self.calls.append("company")
        return self._companies.get(company_id)

    async def members(self, company_id: str):
        self.calls.append("members")
        return list(self._members.get(company_id, []))

    async def period_logs(self, company_id: str, start_date, end_date):
        self.calls.append("period_logs")
        return list(self._logs.get(company_id, []))

    async def today_logs(self, company_id: str, today: date):
        self.calls.append("today_logs")
        return [log for log in self._logs.get(company_id, []) if log.start_date == today]


class FakeCache(WorkLogSummaryCachePort):
    """Cache en memoria que registra lecturas y escrituras; puede lanzar en cada operacion."""

    def __init__(self, stored=None, get_error=None, set_error=None):
        self.store = dict(stored or {})
        self.get_error = get_error
        self.set_error = set_error
        self.gets: list[str] = []
        self.sets: list[tuple[str, str, int]] = []

    def get(self, key: str) -> str | None:
        self.gets.append(key)
        if self.get_error is not None:
            raise self.get_error
        return self.store.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.sets.append((key, value, ttl_seconds))
        if self.set_error is not None:
            raise self.set_error
        self.store[key] = value


def _caso(company_id: str, nombre: str = "Empresa") -> FakeDashboardQuery:
    """Datos fijos de una empresa: un gestor, un trabajador y un turno del trabajador el dia DIA."""
    worker_id = str(uuid.uuid4())
    manager_id = str(uuid.uuid4())
    return FakeDashboardQuery(
        companies={company_id: DashboardCompanyRow(id=company_id, name=nombre, worklog_definitions={})},
        members={
            company_id: [
                DashboardMemberRow(manager_id, "Carlos", "Gestor", "gestor@test.com", "manager", True, 1),
                DashboardMemberRow(worker_id, "Ana", "Lopez", "ana@test.com", "worker", True, 10),
            ]
        },
        logs={
            company_id: [
                DashboardLogRow(worker_id, "particular", DIA, 2.0, 20.0, 16.0, None, "Ana", "Lopez", "ana@test.com")
            ]
        },
    )


def _uso(query, cache) -> GetDashboardSummaryUseCase:
    return GetDashboardSummaryUseCase(query=query, cache=cache)


# --- Cache del resumen (puertos falsos, sin BD) ---


@pytest.mark.asyncio
async def test_segunda_llamada_sale_de_la_cache_sin_consultar():
    # Aplicacion (#233): tras guardar el resumen, la segunda llamada devuelve el valor cacheado sin tocar la BD
    cid = str(uuid.uuid4())
    query = _caso(cid)
    cache = FakeCache()

    primera = await _uso(query, cache).execute(cid, START, END)
    llamadas_tras_la_primera = list(query.calls)
    segunda = await _uso(query, cache).execute(cid, START, END)

    assert segunda == primera
    assert query.calls == llamadas_tras_la_primera
    assert len(cache.sets) == 1


@pytest.mark.asyncio
async def test_acierto_devuelve_el_valor_cacheado_sin_consultar():
    # Aplicacion (#233): si la cache acierta se devuelve json.loads del valor y no se llama al puerto de consulta
    cid = str(uuid.uuid4())
    cacheado = {"company_id": cid, "company_name": "Desde cache"}
    query = _caso(cid)
    cache = FakeCache(stored={dashboard_cache_key(cid, START, END): json.dumps(cacheado)})

    resultado = await _uso(query, cache).execute(cid, START, END)

    assert resultado == cacheado
    assert query.calls == []
    assert cache.gets == [dashboard_cache_key(cid, START, END)]


def test_clave_y_ttl_exactos():
    # Aplicacion (#233): la clave lleva company_id y las fechas en ISO (vacias si no hay fecha); TTL de 300 s
    cid = str(uuid.uuid4())

    assert DASHBOARD_SUMMARY_CACHE_TTL == 300
    assert dashboard_cache_key(cid, START, END) == f"dashboard_summary:{cid}:2026-07-01:2026-07-31"
    assert dashboard_cache_key(cid, None, None) == f"dashboard_summary:{cid}::"


@pytest.mark.asyncio
async def test_guarda_con_clave_exacta_y_ttl_300():
    # Aplicacion (#233): el valor se guarda con la clave exacta y TTL de 300 s
    cid = str(uuid.uuid4())
    cache = FakeCache()

    await _uso(_caso(cid), cache).execute(cid, START, END)

    clave, valor, ttl = cache.sets[0]
    assert clave == dashboard_cache_key(cid, START, END)
    assert ttl == 300
    assert json.loads(valor)["company_id"] == cid


@pytest.mark.asyncio
async def test_resumen_es_json_serializable_y_snake_case():
    # Aplicacion (#233): el dict devuelto tiene las claves snake_case de crud y es serializable a JSON
    cid = str(uuid.uuid4())

    resultado = await _uso(_caso(cid, "Nombre"), FakeCache()).execute(cid, START, END)

    assert set(resultado.keys()) == CLAVES_RESUMEN
    assert resultado["company_id"] == cid
    assert resultado["company_name"] == "Nombre"
    assert resultado["start_date"] == "2026-07-01"
    assert json.loads(json.dumps(resultado)) == resultado


@pytest.mark.asyncio
async def test_error_de_lectura_calcula_sin_propagar():
    # Aplicacion (#233): un fallo al leer la cache se registra y el resumen se calcula igual
    cid = str(uuid.uuid4())
    query = _caso(cid)
    cache = FakeCache(get_error=ConnectionError("redis caido"))

    resultado = await _uso(query, cache).execute(cid, START, END)

    assert "period_logs" in query.calls
    assert resultado["company_id"] == cid


@pytest.mark.asyncio
async def test_error_de_escritura_devuelve_el_resumen():
    # Aplicacion (#233): un fallo al escribir la cache no rompe la respuesta
    cid = str(uuid.uuid4())
    cache = FakeCache(set_error=ConnectionError("redis caido"))

    resultado = await _uso(_caso(cid), cache).execute(cid, START, END)

    assert resultado["company_id"] == cid
    assert len(cache.sets) == 1


@pytest.mark.asyncio
async def test_empresa_inexistente_lanza_valueerror_y_no_cachea():
    # Aplicacion (#233): empresa inexistente lanza ValueError("Company not found") y no escribe cache
    cid = str(uuid.uuid4())
    cache = FakeCache()

    with pytest.raises(ValueError, match="Company not found"):
        await _uso(_caso(str(uuid.uuid4())), cache).execute(cid, START, END)

    assert cache.sets == []


@pytest.mark.asyncio
async def test_una_empresa_nunca_lee_la_cache_de_otra():
    # R-ACC-61 / Aplicacion (#233): la clave incluye company_id; un valor de la empresa A no sirve a la B
    cid_a = str(uuid.uuid4())
    cid_b = str(uuid.uuid4())
    marcador = {"company_id": cid_a, "company_name": "Empresa A"}
    cache = FakeCache(stored={dashboard_cache_key(cid_a, START, END): json.dumps(marcador)})
    query = _caso(cid_b, "Empresa B")

    resultado = await _uso(query, cache).execute(cid_b, START, END)

    assert resultado["company_id"] == cid_b
    assert resultado != marcador
    assert dashboard_cache_key(cid_b, START, END) in cache.gets
    assert "period_logs" in query.calls
