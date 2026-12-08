"""Implementacion de CalendarFeedAccessPort con SQLAlchemy (issue #128, seccion 4).

Une el token con su membresia, usuario y empresa. Solo devuelve alcance si los cuatro estan activos.
"""

from __future__ import annotations

import models
from sqlalchemy import and_
from sqlalchemy.orm import Session

from src.work_log.domain.ports.calendar_feed_access_port import CalendarFeedAccessPort, CalendarFeedScope


class SqlAlchemyCalendarFeedAccessRepository(CalendarFeedAccessPort):
    def __init__(self, db: Session):
        self.db = db

    async def resolve(self, token_hash: str) -> CalendarFeedScope | None:
        fila = (
            self.db.query(
                models.CalendarFeedToken.user_id,
                models.CalendarFeedToken.company_id,
                models.Company.name,
            )
            .select_from(models.CalendarFeedToken)
            .join(
                models.CompanyMember,
                and_(
                    models.CompanyMember.user_id == models.CalendarFeedToken.user_id,
                    models.CompanyMember.company_id == models.CalendarFeedToken.company_id,
                ),
            )
            .join(models.User, models.User.id == models.CalendarFeedToken.user_id)
            .join(models.Company, models.Company.id == models.CalendarFeedToken.company_id)
            .filter(
                models.CalendarFeedToken.token_hash == token_hash,
                models.User.is_active == True,
                models.CompanyMember.is_active == True,
                models.Company.is_active == True,
            )
            .first()
        )
        if fila is None:
            return None
        return CalendarFeedScope(
            user_id=str(fila.user_id),
            company_id=str(fila.company_id),
            company_name=fila.name,
        )
