"""
Paridad del resumen de turnos (#232): GetWorkLogSummaryUseCase frente al snapshot congelado del calculo legacy
(fixtures/summary_parity_snapshot.json, generado antes de retirar crud._compute_work_log_summary), y la consulta
de facturacion SQL cruda frente a GetBillingSummaryUseCase.

El snapshot no contiene uuid: en el resumen, user_id se sustituye por el email del usuario, que el sembrado fija.
Los datos incluyen miembro inactivo con turnos, turno que cruza medianoche, turnos en los bordes del rango,
snapshot de impuestos y importes guardados. El caso de facturacion requiere PostgreSQL.
"""

import json
from datetime import date, time
from pathlib import Path
from types import SimpleNamespace

import models
import pytest
from sqlalchemy import text
from src.work_log.application.use_cases.get_billing_summary import GetBillingSummaryUseCase
from src.work_log.application.use_cases.get_work_log_summary import GetWorkLogSummaryUseCase
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.infrastructure.work_log_query_repository import SqlAlchemyWorkLogQueryRepository

from tests.factories import make_company, make_member, make_user

START = date(2026, 7, 1)
END = date(2026, 7, 31)
DIA = date(2026, 7, 10)
SNAPSHOT_IRPF = {"rate_applied": {"base_rate": 10.0, "is_gross": True}, "tax_applied": {"IRPF": 0.15}}
SNAPSHOT_NETA = {"rate_applied": {"base_rate": 10.0, "is_gross": False}, "tax_applied": {"IRPF": 0.15}}
SNAPSHOT_PATH = Path(__file__).parent / "fixtures" / "summary_parity_snapshot.json"
SNAPSHOT = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

LEGACY_BILLING_SQL = text("""
    SELECT user_id, first_name, last_name, email, type,
           total_hours, total_net, total_gross, unique_days, logs_count,
           is_active, user_total_net
    FROM get_billing_summary(:company_id, :start_date, :end_date)
""")


class EmptyCache(WorkLogSummaryCachePort):
    """Cache falsa vacia: el caso de uso siempre calcula."""

    def get(self, key: str) -> str | None:
        return None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        return None


def _log(db, user, company, *, day, net, gross, snapshot=None, end_day=None, start=time(9, 0), end=time(11, 0),
         type="particular"):
    """Turno con importes guardados y snapshot opcional (mismo formato que test_work_log_aggregates.py)."""
    log = models.WorkLog(
        user_id=user.id,
        company_id=company.id,
        type=type,
        start_date=day,
        end_date=end_day or day,
        start_time=start,
        end_time=end,
        duration=2.0,
        net_amount=net,
        gross_amount=gross,
        calculation_snapshot=snapshot,
        extra_data={},
    )
    db.add(log)
    db.commit()
    return log


def _usuario(db, email: str, apellido: str):
    """Usuario con email y apellido fijos: el orden de by_user y las referencias del snapshot son estables."""
    user = make_user(db, email=email)
    user.last_name = apellido
    db.commit()
    db.refresh(user)
    return user


def _seed(db):
    a = make_company(db, tax_config={"IRPF": 0.15})
    b = make_company(db, tax_config={"IRPF": 0.15})
    c = make_company(db, tax_config={"IRPF": 0.15}, is_active=False)
    manager = _usuario(db, "gestor@paridad.test", "Gestor")
    w1 = _usuario(db, "trabajador1@paridad.test", "Uno")
    w2 = _usuario(db, "trabajador2@paridad.test", "Dos")
    w3 = _usuario(db, "trabajador3@paridad.test", "Tres")
    w4 = _usuario(db, "trabajador4@paridad.test", "Cuatro")
    make_member(db, manager, a, role="manager")
    make_member(db, w1, a, role="worker")
    make_member(db, w2, a, role="worker", is_active=False)
    make_member(db, w3, b, role="worker")
    make_member(db, w4, c, role="worker")
    # Empresa A: dos turnos brutos con el mismo conjunto de impuestos (se agrupan), uno neto y uno que cruza medianoche
    _log(db, w1, a, day=DIA, net=8.50, gross=10.00, snapshot=SNAPSHOT_IRPF)
    _log(db, w1, a, day=DIA, net=4.25, gross=5.00, snapshot=SNAPSHOT_IRPF)
    _log(db, w1, a, day=DIA, net=10.00, gross=11.76, snapshot=SNAPSHOT_NETA, type="tutorial")
    _log(db, w1, a, day=date(2026, 7, 15), end_day=date(2026, 7, 16), start=time(22, 0), end=time(2, 0),
         net=15.00, gross=18.00)
    # Miembro inactivo con turnos: el resumen de empresa completa lo cuenta
    _log(db, w2, a, day=date(2026, 7, 20), net=20.00, gross=24.00)
    # Bordes del rango (inclusivos) y un turno fuera del rango
    _log(db, w1, a, day=START, net=7.00, gross=8.00)
    _log(db, w2, a, day=END, net=3.00, gross=3.50)
    _log(db, w1, a, day=date(2026, 6, 30), net=99.00, gross=99.00)
    # Otras empresas
    _log(db, w3, b, day=DIA, net=100.00, gross=100.00)
    _log(db, w4, c, day=DIA, net=50.00, gross=50.00)
    return SimpleNamespace(a=a, b=b, c=c, manager=manager, w1=w1, w2=w2)


def _numeros(obj) -> list[float]:
    """Todos los valores numericos de un resultado anidado (dict, lista, tupla)."""
    if isinstance(obj, dict):
        return [n for v in obj.values() for n in _numeros(v)]
    if isinstance(obj, (list, tuple)):
        return [n for v in obj for n in _numeros(v)]
    if isinstance(obj, bool):
        return []
    if isinstance(obj, (int, float)):
        return [float(obj)]
    return []


async def _nuevo(db, **filtro):
    use_case = GetWorkLogSummaryUseCase(query=SqlAlchemyWorkLogQueryRepository(db), cache=EmptyCache())
    return await use_case.execute(WorkLogFilter(start_date=START, end_date=END, **filtro))


def _normalizar(db, resumen: dict) -> dict:
    """Sustituye user_id (uuid aleatorio) por el email del usuario, que el sembrado fija."""
    correos = {str(u.id): u.email for u in db.query(models.User).all()}
    for fila in resumen["by_user"]:
        fila["user_id"] = correos[fila["user_id"]]
    return resumen


@pytest.mark.asyncio
async def test_paridad_empresa_completa(db):
    # R-TAR-30 / Aplicacion (#232): resumen de una empresa identico al snapshot legacy, incluido el miembro inactivo
    datos = _seed(db)
    cid = str(datos.a.id)

    nuevo = await _nuevo(db, company_id=cid, only_active_companies=False)

    assert _normalizar(db, nuevo) == SNAPSHOT["empresa_completa"]
    assert nuevo["totals"]["logs_count"] == 7


@pytest.mark.asyncio
async def test_paridad_un_usuario(db):
    # R-TAR-30 (#232): filtro por usuario identico al snapshot legacy
    datos = _seed(db)
    cid, uid = str(datos.a.id), str(datos.w1.id)

    nuevo = await _nuevo(db, company_id=cid, user_id=uid, only_active_companies=False)

    assert _normalizar(db, nuevo) == SNAPSHOT["un_usuario"]


@pytest.mark.asyncio
async def test_paridad_sin_empresa_con_only_active_companies(db):
    # Aplicacion (#232): sin empresa y con only_active_companies se excluye la empresa suspendida
    _seed(db)

    nuevo = await _nuevo(db, company_id=None, only_active_companies=True)

    assert _normalizar(db, nuevo) == SNAPSHOT["sin_empresa_solo_activas"]


@pytest.mark.asyncio
async def test_importes_son_los_guardados_si_no_hay_snapshot_de_impuestos(db):
    # R-TAR-13 (#232): sin tax_applied en el snapshot se suma net_amount guardado, no se recalcula
    company = make_company(db, tax_config={"IRPF": 0.15})
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    _log(db, worker, company, day=DIA, net=37.77, gross=50.00)

    nuevo = await _nuevo(db, company_id=str(company.id), only_active_companies=False)

    numeros = _numeros(nuevo)
    assert 37.77 in numeros
    assert 50.00 in numeros
    assert 42.50 not in numeros  # 50.00 * (1 - 0.15), lo que daria recalcular


@pytest.mark.asyncio
async def test_importes_agrupados_por_snapshot_de_impuestos(db):
    # R-TAR-27 / R-TAR-30 (#232): con tax_applied se aplica la retencion sobre el bruto del grupo;
    # el net_amount guardado (9.99) no interviene en ese total
    company = make_company(db, tax_config={"IRPF": 0.15})
    worker = _usuario(db, "agrupado@paridad.test", "Agrupado")
    make_member(db, worker, company, role="worker")
    _log(db, worker, company, day=DIA, net=9.99, gross=10.00, snapshot=SNAPSHOT_IRPF)
    _log(db, worker, company, day=DIA, net=9.99, gross=5.00, snapshot=SNAPSHOT_IRPF)

    nuevo = await _nuevo(db, company_id=str(company.id), only_active_companies=False)

    assert _normalizar(db, nuevo) == SNAPSHOT["importes_agrupados"]
    assert 12.75 in _numeros(nuevo)  # (10.00 + 5.00) * (1 - 0.15)


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_paridad_facturacion_con_consulta_legacy(db):
    # R-TAR-30 (#232): el resumen de facturacion coincide con la consulta SQL legacy (routers/work_logs.py, retirado)
    datos = _seed(db)
    cid = str(datos.a.id)
    filas = db.execute(
        LEGACY_BILLING_SQL, {"company_id": cid, "start_date": START, "end_date": END}
    ).fetchall()
    legado = sorted(
        (
            {
                "user_id": str(r.user_id),
                "type": r.type,
                "total_hours": float(r.total_hours or 0.0),
                "total_net": float(r.total_net or 0.0),
                "total_gross": float(r.total_gross or 0.0),
                "unique_days": int(r.unique_days or 0),
                "logs_count": int(r.logs_count or 0),
                "is_active": bool(r.is_active),
                "user_total_net": float(r.user_total_net or 0.0),
            }
            for r in filas
        ),
        key=lambda x: (x["user_id"], x["type"]),
    )

    rows = await GetBillingSummaryUseCase(query=SqlAlchemyWorkLogQueryRepository(db)).execute(cid, START, END)
    nuevo = sorted(
        (
            {
                "user_id": str(r.user_id),
                "type": r.type,
                "total_hours": r.total_hours,
                "total_net": r.total_net,
                "total_gross": r.total_gross,
                "unique_days": r.unique_days,
                "logs_count": r.logs_count,
                "is_active": r.is_active,
                "user_total_net": r.user_total_net,
            }
            for r in rows
        ),
        key=lambda x: (x["user_id"], x["type"]),
    )

    assert nuevo == legado


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_facturacion_usa_importes_guardados(db):
    # R-TAR-13 (#232): la facturacion suma gross_amount y net_amount guardados (sin snapshot de impuestos)
    company = make_company(db, tax_config={"IRPF": 0.15})
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    _log(db, worker, company, day=DIA, net=37.77, gross=50.00)

    rows = await GetBillingSummaryUseCase(query=SqlAlchemyWorkLogQueryRepository(db)).execute(
        str(company.id), START, END
    )

    assert sum(float(r.total_net) for r in rows) == pytest.approx(37.77)
    assert sum(float(r.total_gross) for r in rows) == pytest.approx(50.00)
