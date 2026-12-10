"""
Mapeador de persistencia para WorkLog entre SQLAlchemy ORM y la entidad de dominio (sin perdida).
"""

import uuid

import models

from src.work_log.domain.entities.work_log import WorkLog

# Columnas que una edicion puede cambiar: id, usuario, empresa y marcas de tiempo no se reescriben.
MUTABLE_COLUMNS = (
    "type",
    "start_date",
    "end_date",
    "start_time",
    "end_time",
    "duration",
    "description",
    "extra_data",
    "net_amount",
    "gross_amount",
    "calculation_snapshot",
)


def _to_uuid(value):
    if value is None or isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))


def _to_str(value) -> str | None:
    return None if value is None else str(value)


class SqlAlchemyWorkLogMapper:
    @staticmethod
    def to_domain(orm_log: models.WorkLog) -> WorkLog:
        return WorkLog(
            id=_to_str(orm_log.id),
            user_id=str(orm_log.user_id),
            company_id=_to_str(orm_log.company_id),
            type=orm_log.type,
            start_date=orm_log.start_date,
            end_date=orm_log.end_date,
            start_time=orm_log.start_time,
            end_time=orm_log.end_time,
            duration=orm_log.duration,
            description=orm_log.description,
            extra_data=dict(orm_log.extra_data or {}),
            net_amount=orm_log.net_amount,
            gross_amount=orm_log.gross_amount,
            calculation_snapshot=orm_log.calculation_snapshot,
            created_at=orm_log.created_at,
            updated_at=orm_log.updated_at,
        )

    @staticmethod
    def to_orm(domain_log: WorkLog) -> models.WorkLog:
        values = {name: getattr(domain_log, name) for name in MUTABLE_COLUMNS}
        values["user_id"] = _to_uuid(domain_log.user_id)
        values["company_id"] = _to_uuid(domain_log.company_id)
        if domain_log.id is not None:
            values["id"] = _to_uuid(domain_log.id)
        if domain_log.created_at is not None:
            values["created_at"] = domain_log.created_at
        if domain_log.updated_at is not None:
            values["updated_at"] = domain_log.updated_at
        return models.WorkLog(**values)

    @staticmethod
    def apply_to_orm(domain_log: WorkLog, orm_log: models.WorkLog) -> None:
        """Copia a la fila las columnas editables que han cambiado (no toca las que no cambian)."""
        for name in MUTABLE_COLUMNS:
            value = getattr(domain_log, name)
            if getattr(orm_log, name) != value:
                setattr(orm_log, name, value)
