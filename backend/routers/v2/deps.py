"""Fabricas de repositorios y casos de uso de v2 a partir de la sesion de BD de la peticion.

La autorizacion no vive aqui: los routers de v2 reutilizan `routers.deps.require_company`,
`routers.deps.require_platform_admin` y `access_policy`.
"""

from application.use_cases.company.add_member import AddMemberUseCase
from application.use_cases.company.check_member_limit import CheckMemberLimitUseCase
from application.use_cases.company.get_active_membership import GetActiveMembershipUseCase
from application.use_cases.company.get_user_membership_flags import GetUserMembershipFlagsUseCase
from database import get_db
from fastapi import Depends
from infrastructure.persistence.sqlalchemy.repositories.audit_repository import SqlAlchemyAuditLog
from infrastructure.persistence.sqlalchemy.repositories.company_invitation_repository import (
    SqlAlchemyCompanyInvitationRepository,
)
from infrastructure.persistence.sqlalchemy.repositories.company_member_repository import (
    SqlAlchemyCompanyMemberRepository,
)
from infrastructure.persistence.sqlalchemy.repositories.company_repository import (
    SqlAlchemyCompanyRepository,
    SqlAlchemyUserRepository,
)
from sqlalchemy.orm import Session


def get_company_repository(db: Session = Depends(get_db)) -> SqlAlchemyCompanyRepository:
    return SqlAlchemyCompanyRepository(db)


def get_member_repository(db: Session = Depends(get_db)) -> SqlAlchemyCompanyMemberRepository:
    return SqlAlchemyCompanyMemberRepository(db)


def get_user_repository(db: Session = Depends(get_db)) -> SqlAlchemyUserRepository:
    return SqlAlchemyUserRepository(db)


def get_audit_log(db: Session = Depends(get_db)) -> SqlAlchemyAuditLog:
    return SqlAlchemyAuditLog(db)


def get_invitation_repository(db: Session = Depends(get_db)) -> SqlAlchemyCompanyInvitationRepository:
    return SqlAlchemyCompanyInvitationRepository(db)


def get_add_member_use_case(db: Session = Depends(get_db)) -> AddMemberUseCase:
    return AddMemberUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyAuditLog(db),
    )


def get_check_member_limit_use_case(db: Session = Depends(get_db)) -> CheckMemberLimitUseCase:
    return CheckMemberLimitUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
    )


def get_active_membership_use_case(db: Session = Depends(get_db)) -> GetActiveMembershipUseCase:
    return GetActiveMembershipUseCase(SqlAlchemyCompanyMemberRepository(db))


def get_user_membership_flags_use_case(db: Session = Depends(get_db)) -> GetUserMembershipFlagsUseCase:
    return GetUserMembershipFlagsUseCase(SqlAlchemyCompanyMemberRepository(db))
