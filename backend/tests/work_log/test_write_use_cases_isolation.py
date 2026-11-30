"""
Aislamiento entre empresas de los casos de uso de escritura de turnos (#231).

Usan los repositorios SQLAlchemy reales sobre la BD de test (fixture `db`). Un turno de la empresa A
no se puede leer ni modificar ni borrar pasando la empresa B: la respuesta es la misma que para un
id inexistente y el turno queda intacto.
"""

import uuid
from datetime import date, time

import models
import pytest
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.shared.domain.domain_exceptions import EntityNotFoundException, InactiveMembershipException
from src.work_log.application.use_cases.create_work_log import CreateWorkLogUseCase
from src.work_log.application.use_cases.create_work_log_bulk import CreateWorkLogBulkUseCase
from src.work_log.application.use_cases.delete_work_log import DeleteWorkLogUseCase
from src.work_log.application.use_cases.preview_work_log_recalculation import PreviewWorkLogRecalculationUseCase
from src.work_log.application.use_cases.update_work_log import UpdateWorkLogUseCase
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

from tests.factories import make_company, make_member, make_user, make_work_log

RATES = {"particular": {"base_rate": 20}}
MISSING_LOG_MESSAGE = "Work log not found"


class _NoopCache(DashboardCachePort):
    """Cache sin efecto: estos tests no comprueban invalidacion (eso va en test_write_cache_invalidation.py)."""

    def invalidate_company(self, company_id: str) -> None:
        return None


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


def _two_companies(db):
    """Empresa A con un turno de user_a; empresa B con su propio miembro y sin turnos."""
    company_a = make_company(db)
    company_b = make_company(db)
    user_a = make_user(db)
    user_b = make_user(db)
    make_member(db, user_a, company_a, rates_config=RATES)
    make_member(db, user_b, company_b, rates_config=RATES)
    log_a = make_work_log(db, user_a, company_a)
    return company_a, company_b, user_a, user_b, log_a


@pytest.mark.asyncio
async def test_update_foreign_company_returns_same_error_as_missing_id(db):
    # R-TUR-05 y aislamiento por empresa: editar un turno ajeno da el mismo error que un id inexistente
    _, company_b, _, _, log_a = _two_companies(db)
    use_case = UpdateWorkLogUseCase(**_repos(db), cache=_NoopCache())

    with pytest.raises(EntityNotFoundException) as foreign:
        await use_case.execute(
            work_log_id=str(log_a.id),
            company_id=str(company_b.id),
            changes={"description": "intruso"},
            apply_to_group=False,
            recalculate_with_current_rates=False,
        )
    with pytest.raises(EntityNotFoundException) as missing:
        await use_case.execute(
            work_log_id=str(uuid.uuid4()),
            company_id=str(company_b.id),
            changes={"description": "intruso"},
            apply_to_group=False,
            recalculate_with_current_rates=False,
        )

    assert str(foreign.value) == str(missing.value) == MISSING_LOG_MESSAGE


@pytest.mark.asyncio
async def test_update_foreign_company_leaves_log_untouched(db):
    # R-TUR-05 y aislamiento por empresa: el turno de A no cambia cuando B intenta editarlo
    _, company_b, _, _, log_a = _two_companies(db)
    use_case = UpdateWorkLogUseCase(**_repos(db), cache=_NoopCache())

    with pytest.raises(EntityNotFoundException):
        await use_case.execute(
            work_log_id=str(log_a.id),
            company_id=str(company_b.id),
            changes={"description": "intruso"},
            apply_to_group=False,
            recalculate_with_current_rates=False,
        )

    db.refresh(log_a)
    assert log_a.description is None


@pytest.mark.asyncio
async def test_preview_foreign_company_raises_not_found(db):
    # R-TUR-05 y aislamiento por empresa: la vista previa de un turno ajeno no revela el turno
    _, company_b, _, _, log_a = _two_companies(db)
    use_case = PreviewWorkLogRecalculationUseCase(**_repos(db))

    with pytest.raises(EntityNotFoundException) as foreign:
        await use_case.execute(
            work_log_id=str(log_a.id),
            company_id=str(company_b.id),
            changes={"end_time": time(12, 0)},
            apply_to_group=False,
            recalculate_with_current_rates=False,
        )

    assert str(foreign.value) == MISSING_LOG_MESSAGE


@pytest.mark.asyncio
async def test_delete_foreign_company_raises_and_keeps_log(db):
    # R-TUR-05 y aislamiento por empresa: borrar un turno ajeno falla y el turno sigue existiendo
    _, company_b, _, _, log_a = _two_companies(db)
    use_case = DeleteWorkLogUseCase(work_log_repo=SqlAlchemyWorkLogRepository(db), cache=_NoopCache())

    with pytest.raises(EntityNotFoundException) as foreign:
        await use_case.execute(work_log_id=str(log_a.id), company_id=str(company_b.id))

    assert str(foreign.value) == MISSING_LOG_MESSAGE
    assert db.query(models.WorkLog).filter(models.WorkLog.id == log_a.id).count() == 1


@pytest.mark.asyncio
async def test_group_edit_only_touches_logs_of_the_same_company(db):
    # R-TUR-06: apply_to_group solo actua sobre turnos de la misma empresa, aunque otra tenga el mismo group_id
    company_a, company_b, user_a, user_b, _ = _two_companies(db)
    group_id = str(uuid.uuid4())
    log_a1 = make_work_log(db, user_a, company_a, extra_data={"group_id": group_id})
    log_a2 = make_work_log(db, user_a, company_a, start_date=date(2026, 1, 11), extra_data={"group_id": group_id})
    log_b1 = make_work_log(db, user_b, company_b, extra_data={"group_id": group_id})
    use_case = UpdateWorkLogUseCase(**_repos(db), cache=_NoopCache())

    result = await use_case.execute(
        work_log_id=str(log_a1.id),
        company_id=str(company_a.id),
        changes={"description": "grupo"},
        apply_to_group=True,
        recalculate_with_current_rates=False,
    )

    assert result.log.description == "grupo"
    db.refresh(log_a2)
    db.refresh(log_b1)
    assert log_a2.description == "grupo"
    assert log_b1.description is None


@pytest.mark.asyncio
async def test_create_for_user_without_membership_in_target_company_is_rejected(db):
    # R-TUR-03 y R-TUR-01: el turno se crea en la empresa del payload; el usuario debe tener membresia activa en ella
    company_a, company_b, user_a, _, _ = _two_companies(db)
    use_case = CreateWorkLogUseCase(**_repos(db), cache=_NoopCache())

    with pytest.raises(InactiveMembershipException):
        await use_case.execute(data=_create_data(company_b, user_a))

    assert db.query(models.WorkLog).filter(models.WorkLog.company_id == company_b.id).count() == 0


@pytest.mark.asyncio
async def test_bulk_create_with_one_user_without_membership_creates_nothing(db):
    # R-TUR-03: el lote es todo o nada; si un usuario no tiene membresia activa, no se crea ningun turno
    company_a = make_company(db)
    company_b = make_company(db)
    user_ok = make_user(db)
    user_foreign = make_user(db)
    make_member(db, user_ok, company_a, rates_config=RATES)
    make_member(db, user_foreign, company_b, rates_config=RATES)
    data = _create_data(company_a, user_ok, user_ids=[str(user_ok.id), str(user_foreign.id)])
    data.pop("user_id")
    use_case = CreateWorkLogBulkUseCase(**_repos(db), cache=_NoopCache())

    with pytest.raises(InactiveMembershipException):
        await use_case.execute(data=data)

    assert db.query(models.WorkLog).filter(models.WorkLog.company_id == company_a.id).count() == 0
