"""Pruebas unitarias de los casos de uso de meses activos por empresa (#279) con dobles en memoria.

Reglas: #279 (meses activos/inactivos por empresa; el mes se guarda siempre el dia 1), auditoria
`company.plan_months_changed` y aislamiento multiempresa (la lectura y la escritura son por empresa).
La auditoria de cambios reales sigue R-AUD-01 (toda escritura de administracion deja registro) y usa un
nombre de `AuditAction` (R-AUD-05). Los meses activos/inactivos completan el plan de la empresa (R-MOD-22);
solo el PA los lee y escribe (R-EMP-45, R-EMP-49) y la empresa se valida por id (ADR-0004).
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import pytest
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.application.use_cases.list_company_plan_months import ListCompanyPlanMonthsUseCase
from src.module.application.use_cases.set_company_plan_month import SetCompanyPlanMonthUseCase
from src.module.domain.entities.company_plan_month import CompanyPlanMonth
from src.module.domain.ports.company_plan_month_repository_port import CompanyPlanMonthRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException

MSG_COMPANY_NOT_FOUND = "Empresa no encontrada."
AUDIT_ACTION = "company.plan_months_changed"


@dataclass
class _Store:
    """Estado compartido por los dobles: empresas, meses guardados y registros de auditoria."""

    companies: dict = field(default_factory=dict)
    plan_months: dict = field(default_factory=dict)
    audit_entries: list = field(default_factory=list)
    save_calls: int = 0


class _CompanyRepo(CompanyRepositoryPort):
    def __init__(self, store: _Store):
        self.s = store

    async def get_by_id(self, company_id):
        return self.s.companies.get(str(company_id))

    async def get_by_name(self, name):
        raise NotImplementedError("no usado por estos casos de uso")

    async def list_companies(self, *, skip: int = 0, limit: int = 100):
        raise NotImplementedError("no usado por estos casos de uso")

    async def count_companies(self):
        raise NotImplementedError("no usado por estos casos de uso")

    async def save(self, company, *, commit: bool = True):
        raise NotImplementedError("no usado por estos casos de uso")

    async def delete(self, company_id):
        raise NotImplementedError("no usado por estos casos de uso")

    async def count_dependencies(self, company_id):
        raise NotImplementedError("no usado por estos casos de uso")

    async def count_work_logs_by_types(self, company_id, shift_types):
        raise NotImplementedError("no usado por estos casos de uso")

    async def count_member_rates_by_types(self, company_id, shift_types):
        raise NotImplementedError("no usado por estos casos de uso")

    async def remove_shift_types_from_rates(self, company_id, shift_types):
        raise NotImplementedError("no usado por estos casos de uso")


class _PlanMonthRepo(CompanyPlanMonthRepositoryPort):
    def __init__(self, store: _Store):
        self.s = store

    async def list_by_company(self, company_id):
        rows = [row for (cid, _), row in self.s.plan_months.items() if cid == str(company_id)]
        return sorted(rows, key=lambda row: row.month)

    async def get(self, company_id, month):
        return self.s.plan_months.get((str(company_id), month))

    async def save(self, plan_month):
        self.s.save_calls += 1
        self.s.plan_months[(str(plan_month.company_id), plan_month.month)] = plan_month
        return plan_month


class _AuditLog(AuditLogPort):
    """Doble de auditoria: registra cada llamada a record. commit no aplica en el doble."""

    def __init__(self, store: _Store):
        self.s = store

    async def record(self, **kwargs):
        self.s.audit_entries.append(kwargs)
        return uuid.uuid4()

    async def commit(self) -> None:
        return None


@pytest.fixture
def store():
    return _Store()


def _seed_company(store, *, is_active=True) -> Company:
    company = Company(id=str(uuid.uuid4()), name=f"Empresa {uuid.uuid4().hex[:6]}", is_active=is_active)
    store.companies[str(company.id)] = company
    return company


def _seed_plan_month(store, company, month: date, is_active: bool) -> CompanyPlanMonth:
    row = CompanyPlanMonth(company_id=str(company.id), month=month, is_active=is_active, updated_at=datetime.now(UTC))
    store.plan_months[(str(company.id), month)] = row
    return row


def _list_uc(store) -> ListCompanyPlanMonthsUseCase:
    return ListCompanyPlanMonthsUseCase(_CompanyRepo(store), _PlanMonthRepo(store))


def _set_uc(store) -> SetCompanyPlanMonthUseCase:
    return SetCompanyPlanMonthUseCase(_CompanyRepo(store), _PlanMonthRepo(store), _AuditLog(store))


# --- ListCompanyPlanMonthsUseCase (#279) ---


async def test_listar_devuelve_los_meses_de_la_empresa_ordenados_por_mes_asc(store):
    """#279: la lectura devuelve los meses de la empresa en orden ascendente por month."""
    company = _seed_company(store)
    _seed_plan_month(store, company, date(2027, 1, 1), True)
    _seed_plan_month(store, company, date(2026, 11, 1), False)
    _seed_plan_month(store, company, date(2026, 12, 1), True)

    rows = await _list_uc(store).execute(str(company.id))

    assert [row.month for row in rows] == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)]
    assert [row.is_active for row in rows] == [False, True, True]


async def test_listar_no_mezcla_meses_de_otra_empresa(store):
    """#279, aislamiento multiempresa: los meses de otra empresa no aparecen en la lectura."""
    company = _seed_company(store)
    other = _seed_company(store)
    _seed_plan_month(store, company, date(2026, 12, 1), True)
    _seed_plan_month(store, other, date(2026, 12, 1), False)

    rows = await _list_uc(store).execute(str(company.id))

    assert len(rows) == 1
    assert str(rows[0].company_id) == str(company.id)


async def test_listar_empresa_sin_meses_devuelve_lista_vacia(store):
    """#279: una empresa sin meses configurados devuelve lista vacia (no es un error)."""
    company = _seed_company(store)

    rows = await _list_uc(store).execute(str(company.id))

    assert rows == []


async def test_listar_empresa_inexistente_es_404(store):
    """#279: listar los meses de una empresa inexistente lanza EntityNotFoundException."""
    with pytest.raises(EntityNotFoundException) as exc:
        await _list_uc(store).execute(str(uuid.uuid4()))

    assert exc.value.message == MSG_COMPANY_NOT_FOUND


# --- SetCompanyPlanMonthUseCase (#279, auditoria) ---


async def test_empresa_inexistente_es_404_y_no_guarda_ni_audita(store):
    """#279: marcar un mes de una empresa inexistente lanza EntityNotFoundException sin escribir nada."""
    with pytest.raises(EntityNotFoundException) as exc:
        await _set_uc(store).execute(
            actor_id=str(uuid.uuid4()),
            company_id=str(uuid.uuid4()),
            month=date(2026, 5, 1),
            is_active=True,
        )

    assert exc.value.message == MSG_COMPANY_NOT_FOUND
    assert store.save_calls == 0
    assert store.audit_entries == []


async def test_mes_que_no_es_dia_1_se_normaliza_al_dia_1_de_su_mes(store):
    """#279: el mes se guarda siempre el dia 1; una fecha como 2026-05-17 se normaliza a 2026-05-01."""
    company = _seed_company(store)

    result = await _set_uc(store).execute(
        actor_id=str(uuid.uuid4()),
        company_id=str(company.id),
        month=date(2026, 5, 17),
        is_active=True,
    )

    assert result.month == date(2026, 5, 1)
    assert store.plan_months[(str(company.id), date(2026, 5, 1))].is_active is True
    assert (str(company.id), date(2026, 5, 17)) not in store.plan_months


async def test_primer_alta_con_is_active_false_se_guarda_y_audita_con_old_none(store):
    """#279: sin fila previa, un alta con is_active=False se guarda y deja auditoria con old is_active None."""
    company = _seed_company(store)
    actor = str(uuid.uuid4())

    result = await _set_uc(store).execute(
        actor_id=actor, company_id=str(company.id), month=date(2026, 6, 1), is_active=False
    )

    assert result.is_active is False
    assert store.save_calls == 1
    assert len(store.audit_entries) == 1
    entry = store.audit_entries[0]
    assert entry["action"] == AUDIT_ACTION
    assert str(entry["actor_id"]) == actor
    assert str(entry["company_id"]) == str(company.id)
    assert entry["old_value"] == {"month": "2026-06-01", "is_active": None}
    assert entry["new_value"] == {"month": "2026-06-01", "is_active": False}


async def test_cambio_real_guarda_y_audita_old_y_new(store):
    """#279: cambiar un mes existente guarda el nuevo valor y audita old y new con el mes en YYYY-MM-01."""
    company = _seed_company(store)
    _seed_plan_month(store, company, date(2026, 7, 1), True)
    actor = str(uuid.uuid4())

    result = await _set_uc(store).execute(
        actor_id=actor, company_id=str(company.id), month=date(2026, 7, 1), is_active=False
    )

    assert result.is_active is False
    assert store.plan_months[(str(company.id), date(2026, 7, 1))].is_active is False
    assert len(store.audit_entries) == 1
    entry = store.audit_entries[0]
    assert entry["action"] == AUDIT_ACTION
    assert entry["old_value"] == {"month": "2026-07-01", "is_active": True}
    assert entry["new_value"] == {"month": "2026-07-01", "is_active": False}


async def test_mismo_valor_que_ya_hay_no_guarda_ni_audita(store):
    """#279: marcar el mismo valor que ya tiene el mes no escribe en el repositorio ni genera auditoria."""
    company = _seed_company(store)
    _seed_plan_month(store, company, date(2026, 8, 1), True)

    result = await _set_uc(store).execute(
        actor_id=str(uuid.uuid4()), company_id=str(company.id), month=date(2026, 8, 1), is_active=True
    )

    assert result.is_active is True
    assert store.save_calls == 0
    assert store.audit_entries == []


async def test_mismo_valor_con_fecha_no_normalizada_no_guarda_ni_audita(store):
    """#279: el mismo valor enviado con un dia distinto de 1 se normaliza y tampoco guarda ni audita."""
    company = _seed_company(store)
    _seed_plan_month(store, company, date(2026, 8, 1), False)

    await _set_uc(store).execute(
        actor_id=str(uuid.uuid4()), company_id=str(company.id), month=date(2026, 8, 20), is_active=False
    )

    assert store.save_calls == 0
    assert store.audit_entries == []


async def test_escritura_no_cambia_los_meses_de_otra_empresa(store):
    """#279, aislamiento multiempresa: marcar un mes en una empresa no toca el mismo mes de otra."""
    company = _seed_company(store)
    other = _seed_company(store)
    _seed_plan_month(store, other, date(2026, 9, 1), True)

    await _set_uc(store).execute(
        actor_id=str(uuid.uuid4()), company_id=str(company.id), month=date(2026, 9, 1), is_active=False
    )

    assert store.plan_months[(str(other.id), date(2026, 9, 1))].is_active is True
    assert store.plan_months[(str(company.id), date(2026, 9, 1))].is_active is False
