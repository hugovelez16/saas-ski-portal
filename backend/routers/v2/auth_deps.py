"""Fabricas de casos de uso de autenticacion para el router `/v2/auth` (#198)."""

from application.use_cases.auth.activate_two_factor import ActivateTwoFactorUseCase
from application.use_cases.auth.confirm_password_reset import ConfirmPasswordResetUseCase
from application.use_cases.auth.dev_login import DevLoginUseCase
from application.use_cases.auth.dev_status import GetDevStatusUseCase
from application.use_cases.auth.disable_two_factor import DisableTwoFactorUseCase
from application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from application.use_cases.auth.list_sessions import ListSessionsUseCase
from application.use_cases.auth.login import LoginUseCase
from application.use_cases.auth.logout import LogoutUseCase
from application.use_cases.auth.refresh_session import RefreshSessionUseCase
from application.use_cases.auth.request_password_reset import RequestPasswordResetUseCase
from application.use_cases.auth.revoke_session import RevokeSessionUseCase
from application.use_cases.auth.setup_two_factor import SetupTwoFactorUseCase
from application.use_cases.auth.verify_two_factor import VerifyTwoFactorUseCase
from database import get_db
from fastapi import Depends
from infrastructure.persistence.sqlalchemy.repositories.company_repository import SqlAlchemyCompanyRepository
from infrastructure.persistence.sqlalchemy.repositories.user_repository import SqlAlchemyUserRepository
from infrastructure.persistence.sqlalchemy.repositories.user_session_repository import (
    SqlAlchemyUserSessionRepository,
)
from infrastructure.security.auth_adapters import AuthPasswordHasher, EmailUserMailer
from infrastructure.security.auth_services import (
    AuthResetTokenService,
    AuthTokenService,
    AuthTotpService,
    DevSeedAuthAdapter,
    RedisTokenBlacklist,
)
from sqlalchemy.orm import Session


def get_issue_auth_session_use_case(db: Session = Depends(get_db)) -> IssueAuthSessionUseCase:
    return IssueAuthSessionUseCase(SqlAlchemyUserSessionRepository(db), AuthTokenService(db))


def get_login_use_case(db: Session = Depends(get_db)) -> LoginUseCase:
    return LoginUseCase(
        SqlAlchemyUserRepository(db),
        AuthPasswordHasher(),
        DevSeedAuthAdapter(db),
        get_issue_auth_session_use_case(db),
    )


def get_verify_two_factor_use_case(db: Session = Depends(get_db)) -> VerifyTwoFactorUseCase:
    return VerifyTwoFactorUseCase(
        SqlAlchemyUserRepository(db),
        AuthTotpService(),
        RedisTokenBlacklist(),
        get_issue_auth_session_use_case(db),
    )


def get_refresh_session_use_case(db: Session = Depends(get_db)) -> RefreshSessionUseCase:
    return RefreshSessionUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyUserSessionRepository(db),
        SqlAlchemyCompanyRepository(db),
        AuthTokenService(db),
    )


def get_logout_use_case(db: Session = Depends(get_db)) -> LogoutUseCase:
    return LogoutUseCase(SqlAlchemyUserSessionRepository(db), RedisTokenBlacklist())


def get_setup_two_factor_use_case(db: Session = Depends(get_db)) -> SetupTwoFactorUseCase:
    return SetupTwoFactorUseCase(SqlAlchemyUserRepository(db), AuthTotpService())


def get_activate_two_factor_use_case(db: Session = Depends(get_db)) -> ActivateTwoFactorUseCase:
    return ActivateTwoFactorUseCase(SqlAlchemyUserRepository(db), AuthTotpService())


def get_disable_two_factor_use_case(db: Session = Depends(get_db)) -> DisableTwoFactorUseCase:
    return DisableTwoFactorUseCase(SqlAlchemyUserRepository(db), AuthTotpService())


def get_list_sessions_use_case(db: Session = Depends(get_db)) -> ListSessionsUseCase:
    return ListSessionsUseCase(SqlAlchemyUserSessionRepository(db))


def get_revoke_session_use_case(db: Session = Depends(get_db)) -> RevokeSessionUseCase:
    return RevokeSessionUseCase(SqlAlchemyUserSessionRepository(db))


def get_request_password_reset_use_case(db: Session = Depends(get_db)) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(SqlAlchemyUserRepository(db), EmailUserMailer())


def get_confirm_password_reset_use_case(db: Session = Depends(get_db)) -> ConfirmPasswordResetUseCase:
    return ConfirmPasswordResetUseCase(
        SqlAlchemyUserRepository(db),
        AuthResetTokenService(),
        AuthPasswordHasher(),
    )


def get_dev_login_use_case(db: Session = Depends(get_db)) -> DevLoginUseCase:
    return DevLoginUseCase(DevSeedAuthAdapter(db), get_issue_auth_session_use_case(db))


def get_dev_status_use_case(db: Session = Depends(get_db)) -> GetDevStatusUseCase:
    return GetDevStatusUseCase(DevSeedAuthAdapter(db))
