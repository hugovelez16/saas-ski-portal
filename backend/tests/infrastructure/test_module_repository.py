"""Pruebas del repositorio de modulos sobre la BD de test: guardia `company_has_live_module_sync` (#229).

Reglas: R-MOD-11 (vigencia), R-MOD-13 (empresa activa sin modulo vigente responde 403) y aislamiento multiempresa.
Los casos de empresa ajena dan el mismo resultado que una empresa sin el modulo y que company_id None.
"""

import uuid
from datetime import UTC, datetime, timedelta

import models
import pytest
from infrastructure.persistence.sqlalchemy.repositories.module_repository import SqlAlchemyModuleRepository

from tests.factories import make_company


def _module(db, *, is_active: bool = True) -> models.AppModule:
    module = models.AppModule(
        code_name=f"mod_repo_{uuid.uuid4().hex[:8]}",
        name="Modulo",
        is_active=is_active,
    )
    db.add(module)
    db.commit()
    db.refresh(module)
    return module


def _subscribe(db, module, company, status="active", expires_at=None):
    sub = models.ModuleSubscription(
        module_id=module.id,
        company_id=company.id,
        status=models.SubscriptionStatus(status),
        expires_at=expires_at,
    )
    db.add(sub)
    db.commit()
    return sub


def _repo(db) -> SqlAlchemyModuleRepository:
    return SqlAlchemyModuleRepository(db)


def test_empresa_con_suscripcion_vigente_tiene_el_modulo(db):
    """R-MOD-11: una suscripcion active sin vencer da acceso al modulo."""
    module = _module(db)
    company_a = make_company(db)
    _subscribe(db, module, company_a)
    now = datetime.now(UTC)

    assert _repo(db).company_has_live_module_sync(str(company_a.id), module.code_name, now) is True


def test_empresa_ajena_sin_suscripcion_no_tiene_el_modulo(db):
    """Aislamiento: la empresa B no ve el modulo vigente de la empresa A; igual que empresa sin modulo y None."""
    module = _module(db)
    company_a = make_company(db)
    company_b = make_company(db)
    _subscribe(db, module, company_a)
    now = datetime.now(UTC)

    assert _repo(db).company_has_live_module_sync(str(company_b.id), module.code_name, now) is False
    assert _repo(db).company_has_live_module_sync(None, module.code_name, now) is False


def test_empresa_inactiva_no_tiene_el_modulo(db):
    """R-MOD-13: una empresa inactiva no tiene modulos vigentes aunque tenga la suscripcion."""
    module = _module(db)
    company = make_company(db, is_active=False)
    _subscribe(db, module, company)

    assert _repo(db).company_has_live_module_sync(str(company.id), module.code_name, datetime.now(UTC)) is False


def test_modulo_inactivo_no_cuenta_aunque_la_suscripcion_este_vigente(db):
    """R-MOD-05: un modulo con is_active = false no vale como modulo contratado."""
    module = _module(db, is_active=False)
    company = make_company(db)
    _subscribe(db, module, company)

    assert _repo(db).company_has_live_module_sync(str(company.id), module.code_name, datetime.now(UTC)) is False


@pytest.mark.parametrize(
    "status, expires_offset",
    [("cancelled", None), ("expired", None), ("active", -timedelta(days=1))],
    ids=["cancelled", "expired", "active-vencida"],
)
def test_suscripcion_no_vigente_no_da_el_modulo(db, status, expires_offset):
    """R-MOD-11: cancelled, expired o con expires_at pasado no valen."""
    module = _module(db)
    company = make_company(db)
    now = datetime.now(UTC)
    expires = now + expires_offset if expires_offset is not None else None
    _subscribe(db, module, company, status=status, expires_at=expires)

    assert _repo(db).company_has_live_module_sync(str(company.id), module.code_name, now) is False
