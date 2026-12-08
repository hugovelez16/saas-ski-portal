"""Panel de consumo de una empresa: caso de uso GetCompanyUsagePanelUseCase (#281, R-MOD-22, R-MOD-23, R-MOD-26).

Repositorios SQLAlchemy sobre la BD SQLite del fixture `db`. La empresa obtiene su plan de
`platform_settings` (guardado en `settings["_platform"]`, como en el resto de tests de plan).

Reglas: el plan comercial (PLAN_PRICING) calcula adicionales e importe; un plan fuera de PLAN_PRICING es
personalizado (picos sin importes); sin plan solo hay picos. El pico del mes en curso combina la fila guardada
con los miembros activos ahora por rol (monitores = WORKER, responsables = ADMIN o MANAGER); un mes pasado usa
solo la fila guardada y, si no existe, null (nunca 0). `month` se normaliza al dia 1.
"""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.module.application.use_cases.get_company_usage_panel import GetCompanyUsagePanelUseCase
from src.module.infrastructure.company_monthly_usage_repository import SqlAlchemyCompanyMonthlyUsageRepository
from src.shared.domain.domain_exceptions import EntityNotFoundException

from tests.factories import make_company, make_member, make_user

PAST_MONTH = date(2025, 3, 1)


def _current_month() -> date:
    """Mes natural en Europe/Madrid, dia 1 (criterio de R-MOD-23)."""
    return datetime.now(ZoneInfo("Europe/Madrid")).date().replace(day=1)


def _uc(db) -> GetCompanyUsagePanelUseCase:
    return GetCompanyUsagePanelUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyCompanyMonthlyUsageRepository(db),
    )


def _repo(db) -> SqlAlchemyCompanyMonthlyUsageRepository:
    return SqlAlchemyCompanyMonthlyUsageRepository(db)


def _company_with_plan(db, plan: str | None):
    settings = {"_platform": {"plan": plan}} if plan is not None else None
    return make_company(db, settings=settings)


async def _seed_peak(db, company, month: date, monitors: int, managers: int) -> None:
    await _repo(db).raise_peak(str(company.id), month, monitors=monitors, managers=managers)
    db.commit()


def _add_workers(db, company, count: int) -> None:
    for _ in range(count):
        make_member(db, make_user(db), company, role="worker")


def _add_managers(db, company, count: int) -> None:
    for _ in range(count):
        make_member(db, make_user(db), company, role="manager")


# --- Plan comercial (R-MOD-22, R-MOD-26) ---


async def test_pista_verde_con_fila_calcula_extras_e_importe(db):
    """#281 (R-MOD-26): Pista Verde con pico 12 monitores y 1 responsable: 2 adicionales (2 x 9) y total 147."""
    company = _company_with_plan(db, "pista_verde")
    await _seed_peak(db, company, _current_month(), monitors=12, managers=1)

    panel = await _uc(db).execute(str(company.id))

    assert panel.plan == "pista_verde"
    assert panel.plan_kind == "commercial"
    assert (panel.monthly_fee, panel.included_monitors, panel.included_managers) == (129, 10, 1)
    assert (panel.peak_monitors, panel.peak_managers) == (12, 1)
    assert panel.extra_monitors == 2
    assert panel.extra_managers == 0
    assert panel.extra_cost == 18
    assert panel.estimated_total == 147


async def test_plan_roja_sin_adicionales_y_total_399(db):
    """#281 (R-MOD-26): Pista Roja no tiene adicionales; el total es la cuota de 399."""
    company = _company_with_plan(db, "pista_roja")
    await _seed_peak(db, company, _current_month(), monitors=12, managers=1)

    panel = await _uc(db).execute(str(company.id))

    assert panel.plan_kind == "commercial"
    assert panel.extra_monitors == 0
    assert panel.extra_managers == 0
    assert panel.extra_cost == 0
    assert panel.estimated_total == 399


# --- Sin plan y plan personalizado (R-MOD-22) ---


async def test_sin_plan_devuelve_none_con_importes_null_sin_error(db):
    """#281 (R-MOD-22): sin plan el panel no falla; plan y plan_kind son none y los importes van a null."""
    company = _company_with_plan(db, None)
    _add_workers(db, company, 2)

    panel = await _uc(db).execute(str(company.id))

    assert panel.plan is None
    assert panel.plan_kind == "none"
    assert panel.monthly_fee is None
    assert panel.included_monitors is None
    assert panel.included_managers is None
    assert panel.extra_monitors is None
    assert panel.extra_managers is None
    assert panel.extra_cost is None
    assert panel.estimated_total is None


async def test_plan_personalizado_muestra_pico_con_importes_null(db):
    """#281 (R-MOD-22): un plan fuera de PLAN_PRICING es personalizado: hay pico, pero no importes."""
    company = _company_with_plan(db, "personalizado")
    await _seed_peak(db, company, _current_month(), monitors=20, managers=3)

    panel = await _uc(db).execute(str(company.id))

    assert panel.plan == "personalizado"
    assert panel.plan_kind == "custom"
    assert (panel.peak_monitors, panel.peak_managers) == (20, 3)
    assert panel.monthly_fee is None
    assert panel.included_monitors is None
    assert panel.included_managers is None
    assert panel.extra_monitors is None
    assert panel.extra_managers is None
    assert panel.extra_cost is None
    assert panel.estimated_total is None


# --- Pico del mes en curso (R-MOD-23) ---


async def test_mes_en_curso_sin_fila_usa_los_activos_ahora(db):
    """#281 (R-MOD-23): sin fila guardada, el pico del mes en curso son los activos ahora (3 monitores, 1 manager)."""
    company = _company_with_plan(db, None)
    _add_workers(db, company, 3)
    _add_managers(db, company, 1)

    panel = await _uc(db).execute(str(company.id))

    assert panel.month == _current_month()
    assert (panel.peak_monitors, panel.peak_managers) == (3, 1)


async def test_mes_en_curso_con_fila_mayor_gana_a_los_activos(db):
    """#281 (R-MOD-23): el pico del mes en curso es max(fila guardada, activos ahora): la fila (5) gana a 3."""
    company = _company_with_plan(db, None)
    _add_workers(db, company, 3)
    _add_managers(db, company, 1)
    await _seed_peak(db, company, _current_month(), monitors=5, managers=1)

    panel = await _uc(db).execute(str(company.id))

    assert panel.peak_monitors == 5
    assert panel.peak_managers == 1


# --- Mes pasado (R-MOD-23) ---


async def test_mes_pasado_sin_fila_da_pico_null_e_importe_null(db):
    """#281 (R-MOD-23): un mes pasado sin fila no usa los activos de hoy: pico null y estimated_total null."""
    company = _company_with_plan(db, "pista_verde")
    _add_workers(db, company, 3)
    _add_managers(db, company, 1)

    panel = await _uc(db).execute(str(company.id), month=PAST_MONTH)

    assert panel.month == PAST_MONTH
    assert panel.peak_monitors is None
    assert panel.peak_managers is None
    assert panel.estimated_total is None


async def test_mes_pasado_con_fila_devuelve_la_fila(db):
    """#281 (R-MOD-23): un mes pasado con fila muestra la fila guardada, no los activos de hoy."""
    company = _company_with_plan(db, "pista_verde")
    _add_workers(db, company, 3)
    await _seed_peak(db, company, PAST_MONTH, monitors=7, managers=2)

    panel = await _uc(db).execute(str(company.id), month=PAST_MONTH)

    assert (panel.peak_monitors, panel.peak_managers) == (7, 2)
    assert panel.extra_monitors == 0
    assert panel.extra_managers == 1
    assert panel.estimated_total == 179  # 129 + 1 responsable adicional x 50


async def test_month_distinto_de_dia_1_se_normaliza(db):
    """#281 (R-MOD-23): un month con otro dia se normaliza al dia 1 y lee la fila de ese mes."""
    company = _company_with_plan(db, None)
    await _seed_peak(db, company, PAST_MONTH, monitors=4, managers=1)

    panel = await _uc(db).execute(str(company.id), month=date(2025, 3, 17))

    assert panel.month == PAST_MONTH
    assert (panel.peak_monitors, panel.peak_managers) == (4, 1)


# --- Errores y aislamiento (ADR-0004) ---


async def test_empresa_inexistente_lanza_entity_not_found(db):
    """#281: una empresa que no existe lanza EntityNotFoundException (404 en el router)."""
    with pytest.raises(EntityNotFoundException):
        await _uc(db).execute(str(uuid.uuid4()))


async def test_pico_de_otra_empresa_no_se_mezcla(db):
    """#281 (R-MOD-23, aislamiento multiempresa): la fila de la empresa B no altera el panel de la empresa A."""
    company_a = _company_with_plan(db, "pista_verde")
    company_b = _company_with_plan(db, "pista_verde")
    _add_workers(db, company_a, 1)
    await _seed_peak(db, company_b, _current_month(), monitors=9, managers=3)

    panel = await _uc(db).execute(str(company_a.id))

    assert panel.peak_monitors == 1
    assert panel.peak_managers == 0
