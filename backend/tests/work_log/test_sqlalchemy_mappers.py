"""
Pruebas para mapeadores de persistencia SQLAlchemy (WorkLog).
"""

import uuid
from datetime import date, time

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.infrastructure.work_log_mapper import SqlAlchemyWorkLogMapper


def test_work_log_mapper_bidirectional():
    log_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    company_id = str(uuid.uuid4())
    snapshot = {"definition": {"unit": "hours"}, "rate_applied": {"base_rate": 30.0, "is_gross": False}}
    log = WorkLog(
        id=log_id,
        user_id=user_id,
        company_id=company_id,
        type="clase",
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 1),
        start_time=time(9, 0),
        end_time=time(11, 0),
        duration=2.0,
        description="clase privada",
        gross_amount=60.0,
        net_amount=51.0,
        extra_data={"group_id": "grp-99"},
        calculation_snapshot=snapshot,
    )

    orm_log = SqlAlchemyWorkLogMapper.to_orm(log)
    assert orm_log.gross_amount == 60.0
    assert orm_log.net_amount == 51.0
    assert orm_log.extra_data == {"group_id": "grp-99"}
    assert orm_log.calculation_snapshot == snapshot
    assert str(orm_log.user_id) == user_id

    domain_log = SqlAlchemyWorkLogMapper.to_domain(orm_log)
    assert domain_log.column_values() == {**log.column_values(), "created_at": None, "updated_at": None}
    assert domain_log.group_id == "grp-99"


def test_work_log_mapper_keeps_missing_company_as_none():
    log = WorkLog(user_id=str(uuid.uuid4()), type="clase", start_date=date(2026, 2, 1), end_date=date(2026, 2, 1))

    orm_log = SqlAlchemyWorkLogMapper.to_orm(log)

    assert orm_log.company_id is None
    assert SqlAlchemyWorkLogMapper.to_domain(orm_log).company_id is None
