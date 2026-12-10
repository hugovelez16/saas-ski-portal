"""Repositorio SQLAlchemy de `support_reports`."""

import uuid

import models
from sqlalchemy.orm import Session

from src.shared.infrastructure.persistence.transaction import commit_or_rollback
from src.support.domain.entities.support_report import SupportReport, SupportReportView
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class SqlAlchemySupportReportRepository(SupportReportRepositoryPort):
    def __init__(self, db: Session):
        self.db = db

    def _hydrate(self, rows: list[models.SupportReport]) -> list[SupportReportView]:
        if not rows:
            return []
        user_ids = {row.user_id for row in rows if row.user_id is not None}
        company_ids = {row.company_id for row in rows if row.company_id is not None}

        emails: dict[uuid.UUID, str] = {}
        if user_ids:
            emails = dict(self.db.query(models.User.id, models.User.email).filter(models.User.id.in_(user_ids)).all())

        company_names: dict[uuid.UUID, str] = {}
        if company_ids:
            company_names = dict(
                self.db.query(models.Company.id, models.Company.name).filter(models.Company.id.in_(company_ids)).all()
            )

        return [
            SupportReportView(
                id=str(row.id),
                user_id=str(row.user_id),
                user_email=emails.get(row.user_id),
                company_id=str(row.company_id) if row.company_id is not None else None,
                company_name=company_names.get(row.company_id) if row.company_id is not None else None,
                type=row.type,
                subject=row.subject,
                description=row.description,
                url=row.url,
                technical_detail=row.technical_detail,
                user_agent=row.user_agent,
                status=row.status,
                created_at=row.created_at,
            )
            for row in rows
        ]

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

    async def list_reports(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[SupportReportView]]:
        query = self.db.query(models.SupportReport)
        if status is not None:
            query = query.filter(models.SupportReport.status == status)
        if type is not None:
            query = query.filter(models.SupportReport.type == type)

        total = query.count()
        rows = (
            query.order_by(models.SupportReport.created_at.desc(), models.SupportReport.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return total, self._hydrate(rows)

    async def get_by_id(self, report_id: str) -> SupportReportView | None:
        row = self.db.query(models.SupportReport).filter(models.SupportReport.id == uuid.UUID(report_id)).first()
        if row is None:
            return None
        return self._hydrate([row])[0]

    async def update_status(self, report_id: str, status: str) -> SupportReportView | None:
        row = self.db.query(models.SupportReport).filter(models.SupportReport.id == uuid.UUID(report_id)).first()
        if row is None:
            return None
        row.status = status
        commit_or_rollback(self.db)
        return self._hydrate([row])[0]
