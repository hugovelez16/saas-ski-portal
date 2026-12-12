"""Implementacion SQLAlchemy de AuditQueryPort. purge() no confirma: lo hace el caso de uso."""

from datetime import datetime
from uuid import UUID

import audit
import models
from sqlalchemy.orm import Session
from src.audit.domain.entities.audit_log_entry import AuditLogEntry
from src.audit.domain.ports.audit_query_port import AuditQueryPort

# Acciones que aun aparecen en eventos antiguos o se escriben fuera de AuditAction.
LEGACY_ACTIONS = ("2fa_reset", "create_work_log", "create_work_log_bulk", "update_work_log", "delete_work_log")


class SqlAlchemyAuditQuery(AuditQueryPort):
    def __init__(self, db: Session):
        self.db = db

    async def list_logs(
        self,
        *,
        company_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        target_user_id: UUID | None = None,
        action: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[AuditLogEntry]]:
        query = self.db.query(models.AuditLog)
        if company_id is not None:
            query = query.filter(models.AuditLog.company_id == company_id)
        if actor_user_id is not None:
            query = query.filter(models.AuditLog.actor_user_id == actor_user_id)
        if target_user_id is not None:
            query = query.filter(models.AuditLog.target_user_id == target_user_id)
        if action is not None:
            query = query.filter(models.AuditLog.action == action)
        if from_date is not None:
            query = query.filter(models.AuditLog.created_at >= from_date)
        if to_date is not None:
            query = query.filter(models.AuditLog.created_at <= to_date)

        total = query.count()
        rows = (
            query.order_by(models.AuditLog.created_at.desc(), models.AuditLog.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        user_ids = {
            uid
            for row in rows
            for uid in (row.actor_user_id, row.target_user_id)
            if uid is not None
        }
        emails: dict = {}
        if user_ids:
            emails = dict(
                self.db.query(models.User.id, models.User.email).filter(models.User.id.in_(user_ids)).all()
            )

        items = [
            AuditLogEntry(
                id=row.id,
                action=row.action,
                created_at=row.created_at,
                actor_user_id=row.actor_user_id,
                actor_email=emails.get(row.actor_user_id) if row.actor_user_id is not None else None,
                company_id=row.company_id,
                target_user_id=row.target_user_id,
                target_email=emails.get(row.target_user_id) if row.target_user_id is not None else None,
                old_value=row.old_value,
                new_value=row.new_value,
                reason=row.reason,
                extra_data=row.extra_data,
            )
            for row in rows
        ]
        return total, items

    def _purgeable(self, before: datetime, excluded_action: str):
        return self.db.query(models.AuditLog).filter(
            models.AuditLog.created_at < before,
            models.AuditLog.action != excluded_action,
        )

    async def count_purgeable(self, *, before: datetime, excluded_action: str) -> int:
        return self._purgeable(before, excluded_action).count()

    async def purge(self, *, before: datetime, excluded_action: str) -> int:
        return self._purgeable(before, excluded_action).delete(synchronize_session=False)

    def known_actions(self) -> list[str]:
        declared = {v for k, v in vars(audit.AuditAction).items() if k.isupper() and isinstance(v, str)}
        return sorted(declared | set(LEGACY_ACTIONS))
