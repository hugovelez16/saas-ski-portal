"""
Pruebas para mapeadores de persistencia SQLAlchemy (WorkLog).
"""

from decimal import Decimal

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.value_objects.money import Money
from src.work_log.infrastructure.work_log_mapper import SqlAlchemyWorkLogMapper


def test_work_log_mapper_bidirectional():
    from datetime import date, time

    log = WorkLog(
        id="log-1",
        user_id="u1",
        company_id="c1",
        type="clase",
        start_date=date(2026, 2, 1),
        start_time=time(9, 0),
        end_time=time(11, 0),
        duration_hours=2.0,
        gross_amount=Money(60.0),
        net_amount=Money(51.0),
        extra_data={"group_id": "grp-99"},
    )

    orm_log = SqlAlchemyWorkLogMapper.to_orm(log)
    assert orm_log.gross_amount == 60.0
    assert orm_log.net_amount == 51.0
    assert orm_log.extra_data == {"group_id": "grp-99"}

    domain_log = SqlAlchemyWorkLogMapper.to_domain(orm_log)
    assert domain_log.id == "log-1"
    assert domain_log.gross_amount.amount == Decimal("60.00")
    assert domain_log.net_amount.amount == Decimal("51.00")
    assert domain_log.group_id == "grp-99"
