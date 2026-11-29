"""Fabricas de repositorios y casos de uso de v2 a partir de la sesion de BD de la peticion.

La autorizacion no vive aqui: los routers de v2 reutilizan `routers.deps.require_company`,
`routers.deps.require_platform_admin` y `access_policy`.
"""

from application.use_cases.company.add_member import AddMemberUseCase
from application.use_cases.company.check_member_limit import CheckMemberLimitUseCase
from application.use_cases.company.get_active_membership import GetActiveMembershipUseCase
from application.use_cases.company.get_user_membership_flags import GetUserMembershipFlagsUseCase
from application.use_cases.user.change_my_password import ChangeMyPasswordUseCase
from application.use_cases.user.create_user import CreateUserUseCase
from application.use_cases.user.get_my_profile import GetMyProfileUseCase
from application.use_cases.user.get_user import GetUserUseCase
from application.use_cases.user.list_users import ListUsersUseCase
from application.use_cases.user.reset_user_password import ResetUserPasswordUseCase
from application.use_cases.user.reset_user_two_factor import ResetUserTwoFactorUseCase
from application.use_cases.user.set_user_status import SetUserStatusUseCase
from application.use_cases.user.update_my_profile import UpdateMyProfileUseCase
from application.use_cases.user.update_user import UpdateUserUseCase
from database import get_db
from fastapi import Depends
from infrastructure.persistence.sqlalchemy.repositories.audit_repository import SqlAlchemyAuditLog
from infrastructure.persistence.sqlalchemy.repositories.company_invitation_repository import (
    SqlAlchemyCompanyInvitationRepository,
)
from infrastructure.persistence.sqlalchemy.repositories.company_member_repository import (
    SqlAlchemyCompanyMemberRepository,
)
from infrastructure.persistence.sqlalchemy.repositories.company_repository import SqlAlchemyCompanyRepository
from infrastructure.persistence.sqlalchemy.repositories.user_repository import SqlAlchemyUserRepository
from infrastructure.security.auth_adapters import AuthPasswordHasher, EmailUserMailer, RedisTwoFactorFailureStore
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


# --- Usuarios (#197) ---


def get_create_user_use_case(db: Session = Depends(get_db)) -> CreateUserUseCase:
    return CreateUserUseCase(
        SqlAlchemyUserRepository(db),
        AuthPasswordHasher(),
        EmailUserMailer(),
        get_check_member_limit_use_case(db),
        get_add_member_use_case(db),
    )


def get_get_user_use_case(db: Session = Depends(get_db)) -> GetUserUseCase:
    return GetUserUseCase(SqlAlchemyUserRepository(db))


def get_list_users_use_case(db: Session = Depends(get_db)) -> ListUsersUseCase:
    return ListUsersUseCase(SqlAlchemyUserRepository(db))


def get_update_user_use_case(db: Session = Depends(get_db)) -> UpdateUserUseCase:
    return UpdateUserUseCase(SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db))


def get_set_user_status_use_case(db: Session = Depends(get_db)) -> SetUserStatusUseCase:
    return SetUserStatusUseCase(SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db))


def get_reset_user_password_use_case(db: Session = Depends(get_db)) -> ResetUserPasswordUseCase:
    return ResetUserPasswordUseCase(SqlAlchemyUserRepository(db), EmailUserMailer())


def get_reset_user_two_factor_use_case(db: Session = Depends(get_db)) -> ResetUserTwoFactorUseCase:
    return ResetUserTwoFactorUseCase(SqlAlchemyUserRepository(db), SqlAlchemyAuditLog(db), RedisTwoFactorFailureStore())


def get_my_profile_use_case(db: Session = Depends(get_db)) -> GetMyProfileUseCase:
    return GetMyProfileUseCase(SqlAlchemyCompanyMemberRepository(db))


def get_update_my_profile_use_case(db: Session = Depends(get_db)) -> UpdateMyProfileUseCase:
    return UpdateMyProfileUseCase(SqlAlchemyUserRepository(db))


def get_change_my_password_use_case(db: Session = Depends(get_db)) -> ChangeMyPasswordUseCase:
    return ChangeMyPasswordUseCase(SqlAlchemyUserRepository(db), AuthPasswordHasher())
