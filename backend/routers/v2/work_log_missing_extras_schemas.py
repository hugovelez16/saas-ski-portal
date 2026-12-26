"""Esquemas del recalculo de turnos con pluses sin importe (#564, R-TAR-31)."""

from datetime import date

from routers.v2.base_schemas import V2Model


class MissingExtrasRangeIn(V2Model):
    start_date: date
    end_date: date


class MissingExtrasItemOut(V2Model):
    work_log_id: str
    type: str
    start_date: date
    end_date: date
    extras: list[str]
    current_net_amount: float
    current_gross_amount: float
    new_net_amount: float
    new_gross_amount: float


class MissingExtrasRecalculationOut(V2Model):
    """Sin total neto (R-TAR-30): solo totales brutos."""

    items: list[MissingExtrasItemOut]
    count: int
    pending_count: int
    current_gross_total: float
    new_gross_total: float
