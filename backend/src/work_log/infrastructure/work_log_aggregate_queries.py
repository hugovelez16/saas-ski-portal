"""
Consultas SQL de los agregados de turnos (#232). Una funcion por agregado.

Filtros, group_by y order_by de cada agregado siguen el contrato del resumen de turnos.
Devuelven filas crudas; el dominio las convierte en el resumen (work_log_summary_builder).
"""

import models
from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter
from src.work_log.infrastructure.work_log_query_filters import apply_work_log_filter


def query_totals(db: Session, f: WorkLogFilter) -> tuple:
    """(count, sum hours, sum net, sum gross, distinct start_date, distinct user_id) del filtro."""
    logs = models.WorkLog
    query = db.query(
        func.count(logs.id),
        func.sum(logs.duration),
        func.sum(logs.net_amount),
        func.sum(logs.gross_amount),
        func.count(distinct(logs.start_date)),
        func.count(distinct(logs.user_id)),
    ).select_from(logs)
    return tuple(apply_work_log_filter(db, query, f).one())


def query_by_type(db: Session, f: WorkLogFilter) -> list[tuple]:
    """(type, count, sum hours, sum net, sum gross) por tipo, orden por tipo."""
    logs = models.WorkLog
    query = db.query(
        logs.type,
        func.count(logs.id),
        func.sum(logs.duration),
        func.sum(logs.net_amount),
        func.sum(logs.gross_amount),
    ).select_from(logs)
    rows = apply_work_log_filter(db, query, f).group_by(logs.type).order_by(logs.type).all()
    return [tuple(row) for row in rows]


def query_by_day(db: Session, f: WorkLogFilter) -> list[tuple]:
    """(start_date, count, sum hours, sum net, sum gross) por dia de inicio, orden por fecha."""
    logs = models.WorkLog
    query = db.query(
        logs.start_date,
        func.count(logs.id),
        func.sum(logs.duration),
        func.sum(logs.net_amount),
        func.sum(logs.gross_amount),
    ).select_from(logs)
    rows = apply_work_log_filter(db, query, f).group_by(logs.start_date).order_by(logs.start_date).all()
    return [tuple(row) for row in rows]


def query_by_user(db: Session, f: WorkLogFilter) -> list[tuple]:
    """(user_id, first_name, last_name, email, count, sum hours, sum net, sum gross, distinct start_date).

    Orden por apellidos, nombre y user_id; usuario sin registro (outer join) se conserva con nombres nulos.
    """
    logs = models.WorkLog
    query = (
        db.query(
            logs.user_id,
            models.User.first_name,
            models.User.last_name,
            models.User.email,
            func.count(logs.id),
            func.sum(logs.duration),
            func.sum(logs.net_amount),
            func.sum(logs.gross_amount),
            func.count(distinct(logs.start_date)),
        )
        .select_from(logs)
        .outerjoin(models.User, models.User.id == logs.user_id)
    )
    rows = (
        apply_work_log_filter(db, query, f)
        .group_by(logs.user_id, models.User.first_name, models.User.last_name, models.User.email)
        .order_by(models.User.last_name, models.User.first_name, logs.user_id)
        .all()
    )
    return [tuple(row) for row in rows]


def query_net_items(db: Session, f: WorkLogFilter) -> list[tuple]:
    """(user_id, type, start_date, gross_amount, net_amount, calculation_snapshot) de cada turno del filtro."""
    logs = models.WorkLog
    query = db.query(
        logs.user_id,
        logs.type,
        logs.start_date,
        logs.gross_amount,
        logs.net_amount,
        logs.calculation_snapshot,
    ).select_from(logs)
    return [tuple(row) for row in apply_work_log_filter(db, query, f).all()]


def query_unit_items(db: Session, f: WorkLogFilter) -> list[tuple]:
    """(type, start_date, end_date, duration) de cada turno del filtro (#339, totales por unidad)."""
    logs = models.WorkLog
    query = db.query(
        logs.type,
        logs.start_date,
        logs.end_date,
        logs.duration,
    ).select_from(logs)
    return [tuple(row) for row in apply_work_log_filter(db, query, f).all()]
