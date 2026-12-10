"""
Cache del resumen de turnos en GetWorkLogSummaryUseCase (#232).

Acierto, fallo, error de lectura y de escritura (el caso de uso no propaga fallos de Redis) y
ausencia de empresa (no se cachea). Puertos falsos en memoria; no se usa Redis real.
"""

import ast
import json
import uuid
from datetime import date
from pathlib import Path

import pytest
from src.work_log.application.use_cases import get_work_log_summary as summary_module
from src.work_log.application.use_cases.get_work_log_summary import (
    WORK_LOG_SUMMARY_CACHE_TTL,
    GetWorkLogSummaryUseCase,
    summary_cache_key,
)
from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.domain.value_objects.work_log_read_models import SummaryRows

COMPANY_ID = str(uuid.uuid4())
USER_ID = str(uuid.uuid4())
START = date(2026, 5, 1)
END = date(2026, 5, 31)
DAY = date(2026, 5, 10)

ROWS = SummaryRows(
    totals=(2, 3.0, 40.0, 50.0, 1, 1),
    by_type=[("particular", 2, 3.0, 40.0, 50.0)],
    by_day=[(DAY, 2, 3.0, 40.0, 50.0)],
    by_user=[(USER_ID, "Ana", "Lopez", "ana@test.com", 2, 3.0, 40.0, 50.0, 1)],
    net_items=[
        (USER_ID, "particular", DAY, 25.0, 20.0, None),
        (USER_ID, "particular", DAY, 25.0, 20.0, None),
    ],
)


class FakeSummaryCache(WorkLogSummaryCachePort):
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


class FakeQuery(WorkLogQueryPort):
    """Puerto de consulta falso: solo summary_rows tiene comportamiento; cuenta sus llamadas."""

    def __init__(self, rows: SummaryRows = ROWS):
        self.rows = rows
        self.summary_calls = 0

    async def summary_rows(self, f: WorkLogFilter) -> SummaryRows:
        self.summary_calls += 1
        return self.rows

    async def list(self, f, skip, limit):
        raise NotImplementedError

    async def count(self, f):
        raise NotImplementedError

    async def list_for_day(self, company_id, day):
        raise NotImplementedError

    async def billing_summary(self, company_id, start_date, end_date):
        raise NotImplementedError

    async def daily_report_members(self, company_id):
        raise NotImplementedError

    async def company_work_types(self, company_id):
        raise NotImplementedError


def _filter(user_id: str | None = None, company_id: str | None = COMPANY_ID) -> WorkLogFilter:
    return WorkLogFilter(company_id=company_id, user_id=user_id, start_date=START, end_date=END)


def _key(user_id: str | None = None) -> str:
    return f"dashboard_summary:{COMPANY_ID}:wls:{user_id or '-'}:{START.isoformat()}:{END.isoformat()}"


@pytest.mark.asyncio
async def test_acierto_devuelve_valor_cacheado_sin_consultar():
    # Aplicacion (#232): si la cache acierta, se devuelve json.loads del valor y no se llama a summary_rows
    cached = {"totals": {"logs_count": 99}, "by_user": []}
    cache = FakeSummaryCache(stored={_key(): json.dumps(cached)})
    query = FakeQuery()

    result = await GetWorkLogSummaryUseCase(query=query, cache=cache).execute(_filter())

    assert result == cached
    assert query.summary_calls == 0
    assert cache.gets == [_key()]


@pytest.mark.asyncio
async def test_fallo_calcula_y_guarda_con_clave_exacta_y_ttl_300():
    # Aplicacion (#232): en fallo se calcula, se guarda con la clave exacta y TTL de 300 s
    cache = FakeSummaryCache()
    query = FakeQuery()

    result = await GetWorkLogSummaryUseCase(query=query, cache=cache).execute(_filter(user_id=USER_ID))

    assert query.summary_calls == 1
    assert result["totals"]["logs_count"] == 2
    assert len(cache.sets) == 1
    key, value, ttl = cache.sets[0]
    assert key == _key(USER_ID)
    assert ttl == 300
    assert json.loads(value) == json.loads(json.dumps(result))


@pytest.mark.asyncio
async def test_fallo_sin_usuario_usa_guion_en_la_clave():
    # Aplicacion (#232): sin user_id la clave lleva "-" en el lugar del usuario
    cache = FakeSummaryCache()

    await GetWorkLogSummaryUseCase(query=FakeQuery(), cache=cache).execute(_filter(user_id=None))

    assert cache.sets[0][0] == _key(None)
    assert ":wls:-:" in cache.sets[0][0]


@pytest.mark.asyncio
async def test_error_de_lectura_calcula_sin_propagar():
    # Aplicacion (#232): un fallo al leer la cache se registra y el resumen se calcula igual
    cache = FakeSummaryCache(get_error=ConnectionError("redis caido"))
    query = FakeQuery()

    result = await GetWorkLogSummaryUseCase(query=query, cache=cache).execute(_filter())

    assert query.summary_calls == 1
    assert result["totals"]["logs_count"] == 2


@pytest.mark.asyncio
async def test_error_de_escritura_devuelve_el_resumen():
    # Aplicacion (#232): un fallo al escribir la cache no rompe la respuesta
    cache = FakeSummaryCache(set_error=ConnectionError("redis caido"))
    query = FakeQuery()

    result = await GetWorkLogSummaryUseCase(query=query, cache=cache).execute(_filter())

    assert query.summary_calls == 1
    assert result["totals"]["logs_count"] == 2


@pytest.mark.asyncio
async def test_sin_company_id_no_toca_la_cache():
    # Aplicacion (#232): solo se cachea el resumen de una empresa concreta
    cache = FakeSummaryCache()
    query = FakeQuery()

    result = await GetWorkLogSummaryUseCase(query=query, cache=cache).execute(_filter(company_id=None))

    assert query.summary_calls == 1
    assert result["totals"]["logs_count"] == 2
    assert cache.gets == []
    assert cache.sets == []


def test_clave_y_ttl_del_resumen():
    # Aplicacion (#232): constantes publicas de la cache del resumen
    assert WORK_LOG_SUMMARY_CACHE_TTL == 300
    assert summary_cache_key(COMPANY_ID, None, START, END) == _key(None)
    assert summary_cache_key(COMPANY_ID, USER_ID, START, END) == _key(USER_ID)


def test_modulo_del_caso_de_uso_no_importa_redis_ni_sqlalchemy():
    # Aplicacion (#232): el caso de uso solo depende de puertos; no importa redis_config, redis ni sqlalchemy
    arbol = ast.parse(Path(summary_module.__file__).read_text(encoding="utf-8"))
    modulos: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.add(nodo.module)
    prohibidos = sorted(
        m for m in modulos if m.split(".")[0] in {"redis_config", "redis", "sqlalchemy", "models"}
    )
    assert prohibidos == []
