"""Fabricas de dependencias del feed iCal por membresia (issue #128).

Todas comparten la sesion de `get_db`, para que el token y su auditoria vayan en una transaccion.
La empresa de las rutas `/me` sale solo del claim `cid` del usuario autenticado.
"""

from typing import Any, NamedTuple

import auth
from database import get_db
from fastapi import Depends, HTTPException, status
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.membership.application.use_cases.create_calendar_feed_token import CreateCalendarFeedTokenUseCase
from src.membership.application.use_cases.get_calendar_feed_token_status import GetCalendarFeedTokenStatusUseCase
from src.membership.application.use_cases.revoke_calendar_feed_token import RevokeCalendarFeedTokenUseCase
from src.membership.infrastructure.calendar_feed_token_repository import SqlAlchemyCalendarFeedTokenRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.work_log.application.use_cases.get_calendar_feed import GetCalendarFeedUseCase
from src.work_log.infrastructure.calendar_feed_access_repository import SqlAlchemyCalendarFeedAccessRepository
from src.work_log.infrastructure.work_log_query_repository import SqlAlchemyWorkLogQueryRepository


class FeedOwner(NamedTuple):
    user_id: str
    company_id: str


def get_feed_owner(current_user: Any = Depends(auth.get_verified_user)) -> FeedOwner:
    """Usuario y empresa activa (claim `cid`). Sin empresa activa, 403."""
    company_id = getattr(current_user, "active_company_id", None)
    if not company_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sin empresa activa")
    return FeedOwner(user_id=str(current_user.id), company_id=str(company_id))


def get_create_calendar_feed_token_use_case(db=Depends(get_db)) -> CreateCalendarFeedTokenUseCase:
    return CreateCalendarFeedTokenUseCase(
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        token_repo=SqlAlchemyCalendarFeedTokenRepository(db),
        audit=SqlAlchemyAuditLog(db),
    )


def get_revoke_calendar_feed_token_use_case(db=Depends(get_db)) -> RevokeCalendarFeedTokenUseCase:
    return RevokeCalendarFeedTokenUseCase(
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        token_repo=SqlAlchemyCalendarFeedTokenRepository(db),
        audit=SqlAlchemyAuditLog(db),
    )


def get_calendar_feed_token_status_use_case(db=Depends(get_db)) -> GetCalendarFeedTokenStatusUseCase:
    return GetCalendarFeedTokenStatusUseCase(
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        token_repo=SqlAlchemyCalendarFeedTokenRepository(db),
    )


def get_calendar_feed_use_case(db=Depends(get_db)) -> GetCalendarFeedUseCase:
    return GetCalendarFeedUseCase(
        access=SqlAlchemyCalendarFeedAccessRepository(db),
        query=SqlAlchemyWorkLogQueryRepository(db),
    )
