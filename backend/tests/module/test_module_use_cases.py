"""Pruebas unitarias de los casos de uso de modulos y suscripciones (#229) con dobles en memoria.

Reglas: R-MOD-05 (alta y activacion exigen modulo existente y activo, empresa existente),
R-MOD-11 (vigencia), R-MOD-12 (una sola suscripcion vigente por empresa y modulo) y aislamiento multiempresa.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.application.use_cases.create_subscription import CreateSubscriptionUseCase
from src.module.application.use_cases.list_company_modules import ListCompanyModulesUseCase
from src.module.application.use_cases.update_subscription import UpdateSubscriptionUseCase
from src.module.domain.entities.app_module import AppModule
from src.module.domain.entities.module_subscription import (
    LIVE_SUBSCRIPTION_STATUSES,
    SUBSCRIPTION_STATUSES,
    ModuleSubscription,
    SubscriptionCompany,
    SubscriptionView,
)
from src.module.domain.ports.module_repository_port import ModuleRepositoryPort, ModuleSubscriptionRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException, ConflictException, EntityNotFoundException

MSG_MODULE_NOT_FOUND = "Módulo no encontrado."
MSG_COMPANY_NOT_FOUND = "Empresa no encontrada."
MSG_INACTIVE_MODULE = "No se puede suscribir un módulo inactivo."
MSG_SUB_NOT_FOUND = "Suscripción no encontrada."
MSG_DUPLICATE = "La empresa ya tiene este modulo activo"
MSG_ACTIVATE_INACTIVE = "No se puede activar una suscripción de un módulo inactivo."


@dataclass
class _Store:
    """Estado compartido por los dobles: un mismo almacen en memoria para todos los puertos."""

    modules: dict = field(default_factory=dict)
    subs: dict = field(default_factory=dict)
    companies: dict = field(default_factory=dict)


class _ModuleRepo(ModuleRepositoryPort):
    def __init__(self, store: _Store):
        self.s = store

    async def list_modules(self, include_inactive: bool = False):
        return [m for m in self.s.modules.values() if include_inactive or m.is_active]

    async def get_by_id(self, module_id):
        return self.s.modules.get(str(module_id))

    async def get_by_code(self, code_name):
        return next((m for m in self.s.modules.values() if m.code_name == code_name), None)

    async def add(self, code_name, name, description, is_active):
        raise NotImplementedError("no usado por estos casos de uso")

    async def save(self, module):
        self.s.modules[str(module.id)] = module
        return module

    async def list_live_modules_for_company(self, company_id, now):
        live_ids = {
            str(sub.module_id)
            for sub in self.s.subs.values()
            if str(sub.company_id) == str(company_id) and sub.is_live(now)
        }
        return [m for m in self.s.modules.values() if m.is_active and str(m.id) in live_ids]

    def company_has_live_module_sync(self, company_id, code_name, now):
        raise NotImplementedError("no usado por estos casos de uso")


class _SubRepo(ModuleSubscriptionRepositoryPort):
    def __init__(self, store: _Store):
        self.s = store

    async def get_by_id(self, sub_id):
        return self.s.subs.get(str(sub_id))

    async def list_views(self, company_id=None, module_id=None):
        return [
            self._view(sub)
            for sub in self.s.subs.values()
            if (company_id is None or str(sub.company_id) == str(company_id))
            and (module_id is None or str(sub.module_id) == str(module_id))
        ]

    async def exists_live(self, module_id, company_id, now, exclude_id=None):
        return any(
            sub.is_live(now)
            and str(sub.module_id) == str(module_id)
            and str(sub.company_id) == str(company_id)
            and (exclude_id is None or str(sub.id) != str(exclude_id))
            for sub in self.s.subs.values()
        )

    async def add(self, module_id, company_id, status, expires_at, notes):
        sub = ModuleSubscription(
            id=str(uuid.uuid4()),
            module_id=str(module_id),
            company_id=str(company_id),
            status=status,
            expires_at=expires_at,
            notes=notes,
        )
        self.s.subs[sub.id] = sub
        return sub

    async def save(self, subscription):
        self.s.subs[str(subscription.id)] = subscription
        return subscription

    async def get_view(self, sub_id):
        sub = self.s.subs.get(str(sub_id))
        return self._view(sub) if sub is not None else None

    def _view(self, sub):
        module = self.s.modules.get(str(sub.module_id))
        company = self.s.companies.get(str(sub.company_id))
        brief = SubscriptionCompany(id=str(company.id), name=company.name, is_active=company.is_active) if company else None
        return SubscriptionView(subscription=sub, module=module, company=brief)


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


@pytest.fixture
def store():
    return _Store()


def _seed_module(store, *, is_active=True) -> AppModule:
    module = AppModule(id=str(uuid.uuid4()), code_name=f"mod_{uuid.uuid4().hex[:6]}", name="Modulo", is_active=is_active)
    store.modules[str(module.id)] = module
    return module


def _seed_company(store, *, is_active=True) -> Company:
    company = Company(id=str(uuid.uuid4()), name=f"Empresa {uuid.uuid4().hex[:6]}", is_active=is_active)
    store.companies[str(company.id)] = company
    return company


def _seed_sub(store, module, company, status, expires_at=None) -> ModuleSubscription:
    sub = ModuleSubscription(
        id=str(uuid.uuid4()),
        module_id=str(module.id),
        company_id=str(company.id),
        status=status,
        expires_at=expires_at,
        notes="original",
    )
    store.subs[str(sub.id)] = sub
    return sub


def _create_uc(store) -> CreateSubscriptionUseCase:
    return CreateSubscriptionUseCase(_ModuleRepo(store), _SubRepo(store), _CompanyRepo(store))


def _update_uc(store) -> UpdateSubscriptionUseCase:
    return UpdateSubscriptionUseCase(_ModuleRepo(store), _SubRepo(store))


def _past(hours=24) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours)


def _future(hours=24) -> datetime:
    return datetime.now(UTC) + timedelta(hours=hours)


# --- CreateSubscriptionUseCase (R-MOD-05, R-MOD-12) ---


async def test_crear_suscripcion_modulo_inexistente_es_404(store):
    """R-MOD-05: el modulo debe existir."""
    company = _seed_company(store)

    with pytest.raises(EntityNotFoundException) as exc:
        await _create_uc(store).execute(
            module_id=str(uuid.uuid4()), company_id=str(company.id), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_MODULE_NOT_FOUND


async def test_crear_suscripcion_modulo_inactivo_es_400(store):
    """R-MOD-05: un modulo inactivo no se puede suscribir."""
    module = _seed_module(store, is_active=False)
    company = _seed_company(store)

    with pytest.raises(BadRequestException) as exc:
        await _create_uc(store).execute(
            module_id=str(module.id), company_id=str(company.id), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_INACTIVE_MODULE
    assert store.subs == {}


async def test_crear_suscripcion_empresa_inexistente_es_404(store):
    """R-MOD-05: la empresa debe existir."""
    module = _seed_module(store)

    with pytest.raises(EntityNotFoundException) as exc:
        await _create_uc(store).execute(
            module_id=str(module.id), company_id=str(uuid.uuid4()), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_COMPANY_NOT_FOUND


async def test_crear_suscripcion_modulo_inexistente_se_comprueba_antes_que_empresa(store):
    """R-MOD-05: el orden de comprobacion es modulo (404), modulo activo (400) y empresa (404)."""
    with pytest.raises(EntityNotFoundException) as exc:
        await _create_uc(store).execute(
            module_id=str(uuid.uuid4()), company_id=str(uuid.uuid4()), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_MODULE_NOT_FOUND


async def test_crear_suscripcion_modulo_inactivo_se_comprueba_antes_que_empresa(store):
    """R-MOD-05: con modulo inactivo y empresa inexistente gana el error del modulo (400)."""
    module = _seed_module(store, is_active=False)

    with pytest.raises(BadRequestException) as exc:
        await _create_uc(store).execute(
            module_id=str(module.id), company_id=str(uuid.uuid4()), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_INACTIVE_MODULE


@pytest.mark.parametrize("existing_status", ["active", "trial"])
async def test_duplicado_vigente_es_409(store, existing_status):
    """R-MOD-12: otra suscripcion vigente del mismo modulo y empresa da 409."""
    module = _seed_module(store)
    company = _seed_company(store)
    _seed_sub(store, module, company, existing_status)

    with pytest.raises(ConflictException) as exc:
        await _create_uc(store).execute(
            module_id=str(module.id), company_id=str(company.id), status="active", expires_at=None, notes=None
        )

    assert exc.value.message == MSG_DUPLICATE


@pytest.mark.parametrize(
    "existing_status, existing_expires",
    [("cancelled", None), ("expired", None), ("active", "past")],
    ids=["cancelled", "expired", "active-vencida"],
)
async def test_duplicado_no_vigente_no_bloquea(store, existing_status, existing_expires):
    """R-MOD-11, R-MOD-12: cancelled, expired o vencida no cuentan como duplicado."""
    module = _seed_module(store)
    company = _seed_company(store)
    expires = _past() if existing_expires == "past" else None
    _seed_sub(store, module, company, existing_status, expires_at=expires)

    view = await _create_uc(store).execute(
        module_id=str(module.id), company_id=str(company.id), status="active", expires_at=None, notes=None
    )

    assert view.subscription.status == "active"
    assert view.subscription.module_id == str(module.id)


async def test_crear_cancelled_con_otra_vigente_no_da_409(store):
    """R-MOD-12: solo las suscripciones vigentes generan conflicto; una nueva cancelled se acepta."""
    module = _seed_module(store)
    company = _seed_company(store)
    _seed_sub(store, module, company, "active")

    view = await _create_uc(store).execute(
        module_id=str(module.id), company_id=str(company.id), status="cancelled", expires_at=None, notes=None
    )

    assert view.subscription.status == "cancelled"


# --- UpdateSubscriptionUseCase (R-MOD-05, R-MOD-12) ---


async def test_actualizar_suscripcion_inexistente_es_404(store):
    """R-MOD-08: cambiar una suscripcion inexistente responde 404."""
    with pytest.raises(EntityNotFoundException) as exc:
        await _update_uc(store).execute(sub_id=str(uuid.uuid4()), changes={"status": "active"})

    assert exc.value.message == MSG_SUB_NOT_FOUND


async def test_reactivar_con_otra_vigente_es_409(store):
    """R-MOD-12: reactivar a active una suscripcion cuando ya hay otra vigente de la misma empresa y modulo da 409."""
    module = _seed_module(store)
    company = _seed_company(store)
    _seed_sub(store, module, company, "active")
    cancelled = _seed_sub(store, module, company, "cancelled")

    with pytest.raises(ConflictException) as exc:
        await _update_uc(store).execute(sub_id=cancelled.id, changes={"status": "active"})

    assert exc.value.message == MSG_DUPLICATE


async def test_reactivar_con_modulo_inactivo_es_400(store):
    """R-MOD-05: no se activa una suscripcion cuyo modulo esta inactivo."""
    module = _seed_module(store, is_active=False)
    company = _seed_company(store)
    cancelled = _seed_sub(store, module, company, "cancelled")

    with pytest.raises(BadRequestException) as exc:
        await _update_uc(store).execute(sub_id=cancelled.id, changes={"status": "active"})

    assert exc.value.message == MSG_ACTIVATE_INACTIVE
    assert store.subs[cancelled.id].status == "cancelled"


async def test_actualizar_solo_aplica_los_campos_enviados(store):
    """Solo se modifican las claves recibidas en changes; el resto de campos queda igual."""
    module = _seed_module(store)
    company = _seed_company(store)
    expires = _future()
    sub = _seed_sub(store, module, company, "active", expires_at=expires)

    view = await _update_uc(store).execute(sub_id=sub.id, changes={"notes": "nueva nota"})

    assert view.subscription.notes == "nueva nota"
    assert view.subscription.status == "active"
    assert view.subscription.expires_at == expires


# --- ModuleSubscription.is_live (R-MOD-11) ---


def test_listas_de_estados_vigentes_y_validos():
    """R-MOD-11: solo active y trial son vigentes; el conjunto de estados completo es el de la entidad."""
    assert LIVE_SUBSCRIPTION_STATUSES == ("active", "trial")
    assert SUBSCRIPTION_STATUSES == ("active", "trial", "cancelled", "expired")
    assert ModuleSubscription.is_live_status("trial") is True
    assert ModuleSubscription.is_live_status("cancelled") is False


@pytest.mark.parametrize(
    "status, expires_offset, expected",
    [
        ("active", None, True),
        ("trial", None, True),
        ("active", timedelta(days=1), True),
        ("cancelled", None, False),
        ("expired", None, False),
        ("active", -timedelta(days=1), False),
        ("trial", -timedelta(hours=1), False),
    ],
    ids=["active", "trial", "active-futura", "cancelled", "expired", "active-vencida", "trial-vencida"],
)
def test_is_live_segun_estado_y_vencimiento(status, expires_offset, expected):
    """R-MOD-11: vigente = status active/trial y (sin expires_at o expires_at posterior a now)."""
    now = datetime.now(UTC)
    expires = now + expires_offset if expires_offset is not None else None
    sub = ModuleSubscription(
        id=str(uuid.uuid4()),
        module_id=str(uuid.uuid4()),
        company_id=str(uuid.uuid4()),
        status=status,
        expires_at=expires,
    )

    assert sub.is_live(now) is expected


# --- ListCompanyModulesUseCase: aislamiento multiempresa (R-MOD-16) ---


async def test_empresa_ajena_no_ve_modulos_de_otra_empresa(store):
    """Aislamiento: la empresa B sin suscripcion recibe [] aunque A tenga el modulo vigente."""
    module = _seed_module(store)
    company_a = _seed_company(store)
    company_b = _seed_company(store)
    _seed_sub(store, module, company_a, "active")
    uc = ListCompanyModulesUseCase(_ModuleRepo(store))

    modules_a = await uc.execute(company_id=str(company_a.id))
    modules_b = await uc.execute(company_id=str(company_b.id))
    modules_missing = await uc.execute(company_id=str(uuid.uuid4()))

    assert [m.code_name for m in modules_a] == [module.code_name]
    assert modules_b == []
    assert modules_missing == []
