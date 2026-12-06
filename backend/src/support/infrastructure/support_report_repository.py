"""Repositorio SQLAlchemy de `support_reports`."""

import uuid

import models
from sqlalchemy.orm import Session

from src.shared.infrastructure.persistence.transaction import commit_or_rollback
from src.support.domain.entities.support_report import SupportReport
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class SqlAlchemySupportReportRepository(SupportReportRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    async def add(self, report: SupportReport) -> SupportReport:
        orm = models.SupportReport(
            id=uuid.UUID(report.id),
            user_id=uuid.UUID(report.user_id),
            company_id=uuid.UUID(report.company_id) if report.company_id else None,
            type=report.type,
            subject=report.subject,
            description=report.description,
            url=report.url,
            technical_detail=report.technical_detail,
            user_agent=report.user_agent,
            status=report.status,
            created_at=report.created_at,
        )
        self.db.add(orm)
        commit_or_rollback(self.db)
        return report
