"""Fuente de turnos proximos para los recordatorios (adaptador de `WorkLogReminderSourcePort`, issue #99).

La hora de inicio es `start_date` + `start_time` en Europe/Madrid (MADRID_TZ). Solo cuentan los turnos con hora de
inicio y de miembros activos de la empresa (un miembro dado de baja no recibe recordatorios). Un turno cancelado o borrado ya no existe en `work_logs`, asi que no aparece.
"""

from datetime import UTC, datetime, timedelta

import models
from sqlalchemy import and_
from sqlalchemy.orm import Session

from src.module.domain.plan_pricing import MADRID_TZ
from src.push.domain.ports.work_log_reminder_source_port import UpcomingWorkLog, WorkLogReminderSourcePort


class SqlAlchemyWorkLogReminderSource(WorkLogReminderSourcePort):
    def __init__(self, db: Session):
        self.db = db

    async def list_starting_between(self, start_utc: datetime, end_utc: datetime) -> list[UpcomingWorkLog]:
        # Margen de un dia a cada lado: la zona horaria puede desplazar la fecha local del turno.
        first_day = start_utc.astimezone(MADRID_TZ).date() - timedelta(days=1)
        last_day = end_utc.astimezone(MADRID_TZ).date() + timedelta(days=1)
        rows = (
            self.db.query(models.WorkLog, models.Company.name)
            .join(models.Company, models.Company.id == models.WorkLog.company_id)
            .join(
                models.CompanyMember,
                and_(
                    models.CompanyMember.company_id == models.WorkLog.company_id,
                    models.CompanyMember.user_id == models.WorkLog.user_id,
                ),
            )
            .filter(
                models.CompanyMember.is_active.is_(True),
                models.WorkLog.company_id.isnot(None),
                models.WorkLog.start_time.isnot(None),
                models.WorkLog.start_date >= first_day,
                models.WorkLog.start_date <= last_day,
            )
            .all()
        )
        upcoming: list[UpcomingWorkLog] = []
        for work_log, company_name in rows:
            starts_at = datetime.combine(work_log.start_date, work_log.start_time, tzinfo=MADRID_TZ).astimezone(UTC)
            if not start_utc <= starts_at <= end_utc:
                continue
            upcoming.append(
                UpcomingWorkLog(
                    company_id=str(work_log.company_id),
                    company_name=company_name,
                    user_id=str(work_log.user_id),
                    work_type=work_log.type,
                    starts_at_utc=starts_at,
                )
            )
        return upcoming
