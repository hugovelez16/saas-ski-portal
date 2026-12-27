"""
Implementacion de WorkLogRepositoryPort utilizando SQLAlchemy.

Toda consulta de escritura filtra por empresa. `add*` y `update*` confirman; ante un error hacen rollback.
"""

from datetime import date

import models
from sqlalchemy.orm import Session

from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.work_log_repository_port import WorkLogRepositoryPort
from src.work_log.infrastructure.work_log_mapper import SqlAlchemyWorkLogMapper


class SqlAlchemyWorkLogRepository(WorkLogRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _in_company(self, log_id: str, company_id: str | None):
        return self.db.query(models.WorkLog).filter(
            models.WorkLog.id == log_id, models.WorkLog.company_id == company_id
        )

    async def get_by_id(self, log_id: str) -> WorkLog | None:
        orm_log = self.db.query(models.WorkLog).filter(models.WorkLog.id == log_id).first()
        return SqlAlchemyWorkLogMapper.to_domain(orm_log) if orm_log else None

    async def get_in_company(self, log_id: str, company_id: str | None, *, for_update: bool = False) -> WorkLog | None:
        query = self._in_company(log_id, company_id)
        if for_update:
            query = query.with_for_update().populate_existing()
        orm_log = query.first()
        return SqlAlchemyWorkLogMapper.to_domain(orm_log) if orm_log else None

    async def list_group(self, company_id: str | None, group_id: str, *, for_update: bool = False) -> list[WorkLog]:
        query = self.db.query(models.WorkLog).filter(
            models.WorkLog.company_id == company_id,
            models.WorkLog.extra_data["group_id"].as_string() == str(group_id),
        )
        if for_update:
            # Orden de bloqueo por id ascendente (ver comentario sobre la clase del puerto).
            query = query.with_for_update().populate_existing().order_by(models.WorkLog.id)
        orm_logs = query.all()
        return [SqlAlchemyWorkLogMapper.to_domain(log) for log in orm_logs]

    async def list_member_range(
        self, company_id: str, user_id: str, start_date: date, end_date: date, *, for_update: bool = False
    ) -> list[WorkLog]:
        query = self.db.query(models.WorkLog).filter(
            models.WorkLog.company_id == company_id,
            models.WorkLog.user_id == user_id,
            models.WorkLog.end_date >= start_date,
            models.WorkLog.start_date <= end_date,
        )
        if not for_update:
            orm_logs = query.order_by(models.WorkLog.start_date, models.WorkLog.start_time, models.WorkLog.id).all()
            return [SqlAlchemyWorkLogMapper.to_domain(o) for o in orm_logs]
        # Bloqueo en orden de id ascendente (#591); despues se relee esas filas en el orden de fechas
        locked_ids = [o.id for o in query.order_by(models.WorkLog.id).with_for_update().all()]
        if not locked_ids:
            return []
        orm_logs = (
            self.db.query(models.WorkLog)
            .filter(models.WorkLog.id.in_(locked_ids))
            .populate_existing()
            .order_by(models.WorkLog.start_date, models.WorkLog.start_time, models.WorkLog.id)
            .all()
        )
        return [SqlAlchemyWorkLogMapper.to_domain(o) for o in orm_logs]

    async def release_locks(self) -> None:
        self.db.rollback()

    async def list_overlap_candidates(self, log: WorkLog) -> list[WorkLog]:
        orm_logs = (
            self.db.query(models.WorkLog)
            .filter(
                models.WorkLog.user_id == log.user_id,
                models.WorkLog.company_id == log.company_id,
                models.WorkLog.id != log.id,
                models.WorkLog.start_date <= log.end_date,
                models.WorkLog.end_date >= log.start_date,
            )
            .all()
        )
        return [SqlAlchemyWorkLogMapper.to_domain(o) for o in orm_logs]

    async def add(self, log: WorkLog) -> WorkLog:
        return (await self.add_many([log]))[0]

    async def add_many(self, logs: list[WorkLog]) -> list[WorkLog]:
        orm_logs = [SqlAlchemyWorkLogMapper.to_orm(log) for log in logs]
        try:
            self.db.add_all(orm_logs)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        for orm_log in orm_logs:
            self.db.refresh(orm_log)
        return [SqlAlchemyWorkLogMapper.to_domain(o) for o in orm_logs]

    async def update(self, log: WorkLog) -> WorkLog:
        return (await self.update_many([log]))[0]

    async def update_many(self, logs: list[WorkLog]) -> list[WorkLog]:
        try:
            orm_logs = []
            for log in logs:
                orm_log = self._in_company(log.id, log.company_id).first()
                if orm_log is None:
                    raise LookupError("Work log not found")
                SqlAlchemyWorkLogMapper.apply_to_orm(log, orm_log)
                orm_logs.append(orm_log)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        for orm_log in orm_logs:
            self.db.refresh(orm_log)
        return [SqlAlchemyWorkLogMapper.to_domain(o) for o in orm_logs]

    async def delete_in_company(self, log_id: str, company_id: str | None) -> bool:
        orm_log = self._in_company(log_id, company_id).first()
        if orm_log is None:
            return False
        self.db.delete(orm_log)
        self.db.commit()
        return True
