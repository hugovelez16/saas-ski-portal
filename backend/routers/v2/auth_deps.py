"""Fabricas de casos de uso de autenticacion para el router `/v2/auth` (#198)."""

from datetime import UTC, datetime

import auth
from database import get_db
from fastapi import BackgroundTasks, Depends, Request
from sqlalchemy.orm import Session
from src.access.application.use_cases.auth.activate_two_factor import ActivateTwoFactorUseCase
from src.access.application.use_cases.auth.admin_list_user_sessions import AdminListUserSessionsUseCase
from src.access.application.use_cases.auth.admin_revoke_user_sessions import AdminRevokeUserSessionsUseCase
from src.access.application.use_cases.auth.confirm_password_reset import ConfirmPasswordResetUseCase
from src.access.application.use_cases.auth.dev_login import DevLoginUseCase
from src.access.application.use_cases.auth.dev_status import GetDevStatusUseCase
from src.access.application.use_cases.auth.disable_two_factor import DisableTwoFactorUseCase
from src.access.application.use_cases.auth.google_sign_in import GoogleSignInUseCase
from src.access.application.use_cases.auth.impersonate_user import ImpersonateUserUseCase
from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.list_sessions import ListSessionsUseCase
from src.access.application.use_cases.auth.login import LoginUseCase
from src.access.application.use_cases.auth.logout import LogoutUseCase
from src.access.application.use_cases.auth.refresh_session import RefreshSessionUseCase
from src.access.application.use_cases.auth.register_user import RegisterUserUseCase
from src.access.application.use_cases.auth.request_password_reset import RequestPasswordResetUseCase
from src.access.application.use_cases.auth.resend_verification import ResendVerificationUseCase
from src.access.application.use_cases.auth.revoke_session import RevokeSessionUseCase
from src.access.application.use_cases.auth.setup_two_factor import SetupTwoFactorUseCase
from src.access.application.use_cases.auth.stop_impersonation import StopImpersonationUseCase
from src.access.application.use_cases.auth.switch_scope import SwitchScopeUseCase
from src.access.application.use_cases.auth.verify_email import VerifyEmailUseCase
from src.access.application.use_cases.auth.verify_two_factor import VerifyTwoFactorUseCase
from src.access.domain.ports.oauth_provider_port import GoogleOAuthProviderPort
from src.access.infrastructure.email_verification_repository import SqlAlchemyEmailVerificationRepository
from src.access.infrastructure.google_oauth_provider import AuthlibGoogleOAuthProvider
from src.access.infrastructure.public_registration_notifier import PushPublicRegistrationNotifier
from src.access.infrastructure.redis_rate_limiter import RedisRateLimiter
from src.access.infrastructure.registration_abuse_signal import PushRegistrationAbuseSignal
from src.access.infrastructure.security.auth_adapters import (
    AuthPasswordHasher,
    EmailUserMailer,
    EmailVerificationMailer,
)
from src.access.infrastructure.security.auth_services import (
    AuthResetTokenService,
    AuthTokenService,
    AuthTotpService,
    DevSeedAuthAdapter,
    RedisTokenBlacklist,
)
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.access.infrastructure.user_session_repository import SqlAlchemyUserSessionRepository
from src.access.infrastructure.verification_failure_alert import PushVerificationFailureAlert
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.application.use_cases.notify_public_registration import NotifyPublicRegistrationUseCase
from src.push.application.use_cases.notify_registration_abuse import NotifyRegistrationAbuseUseCase
from src.push.infrastructure.abuse_counter import RedisAbuseCounter
from src.push.infrastructure.background_tasks_queue import DetachedNotificationQueue
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.operational_alert_triggers import schedule_redis_down_alert
from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients
from src.push.infrastructure.registration_activity import SqlAlchemyRegistrationActivity

from routers.v2.push_deps import get_enqueue_platform_admin_notification_use_case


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
    return LogoutUseCase(
        SqlAlchemyUserSessionRepository(db),
        RedisTokenBlacklist(),
        AuthTokenService(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyAuditLog(db),
    )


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


def get_admin_list_user_sessions_use_case(db: Session = Depends(get_db)) -> AdminListUserSessionsUseCase:
    return AdminListUserSessionsUseCase(
        SqlAlchemyUserRepository(db), SqlAlchemyUserSessionRepository(db), SqlAlchemyAuditLog(db)
    )


def get_admin_revoke_user_sessions_use_case(db: Session = Depends(get_db)) -> AdminRevokeUserSessionsUseCase:
    return AdminRevokeUserSessionsUseCase(
        SqlAlchemyUserRepository(db), SqlAlchemyUserSessionRepository(db), SqlAlchemyAuditLog(db)
    )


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


def get_switch_scope_use_case(db: Session = Depends(get_db)) -> SwitchScopeUseCase:
    return SwitchScopeUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserSessionRepository(db),
        AuthTokenService(db),
    )


def get_impersonate_user_use_case(db: Session = Depends(get_db)) -> ImpersonateUserUseCase:
    return ImpersonateUserUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyUserSessionRepository(db),
        AuthTokenService(db),
        SqlAlchemyAuditLog(db),
    )


def get_stop_impersonation_use_case(db: Session = Depends(get_db)) -> StopImpersonationUseCase:
    return StopImpersonationUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyUserSessionRepository(db),
        AuthTokenService(db),
        RedisTokenBlacklist(),
        SqlAlchemyAuditLog(db),
    )


async def require_stop_impersonation_auth(request: Request, db: Session = Depends(get_db)) -> None:
    """Exige sesion para stop-impersonation (#227). Un token de suplantacion con firma valida sirve aunque
    haya caducado (el fin de la suplantacion debe poder auditarse), siempre que su iat no sea anterior a la
    vida del refresh (#242); en otro caso rige get_current_user (401)."""
    access_token = auth.get_token_from_request(request)
    refresh_token = request.cookies.get("refresh_token")
    if AuthTokenService(db).extract_impersonation_ids([access_token, refresh_token]) is not None:
        return
    await auth.get_current_user(token=access_token, db=db)


def get_public_registration_notifier(background_tasks: BackgroundTasks, db: Session) -> PushPublicRegistrationNotifier:
    """Aviso al PA por alta publica (#469): caso de uso de rafagas sobre la cola de fondo de la peticion."""
    use_case = NotifyPublicRegistrationUseCase(
        activity=SqlAlchemyRegistrationActivity(db),
        enqueue=get_enqueue_platform_admin_notification_use_case(background_tasks, db),
        now=lambda: datetime.now(UTC),
    )
    return PushPublicRegistrationNotifier(db, use_case)


def get_registration_abuse_signal(db: Session) -> PushRegistrationAbuseSignal:
    """Avisos al PA por abuso de registro, verificacion y reenvio (#470). La cola no usa BackgroundTasks, que
    FastAPI descarta en las respuestas de error."""
    use_case = NotifyRegistrationAbuseUseCase(
        counter=RedisAbuseCounter(),
        enqueue=EnqueuePlatformAdminNotificationUseCase(
            recipients=SqlAlchemyPlatformAdminRecipients(db),
            events=SqlAlchemyNotificationEventRepository(db),
            queue=DetachedNotificationQueue(),
            now=lambda: datetime.now(UTC),
        ),
    )
    return PushRegistrationAbuseSignal(db, use_case)


def get_register_user_use_case(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> RegisterUserUseCase:
    return RegisterUserUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyEmailVerificationRepository(db),
        AuthPasswordHasher(),
        EmailVerificationMailer(),
        SqlAlchemyAuditLog(db),
        RedisRateLimiter(on_down=schedule_redis_down_alert),
        registration_notifier=get_public_registration_notifier(background_tasks, db),
        abuse_signal=get_registration_abuse_signal(db),
        verification_failure_alert=PushVerificationFailureAlert(),
    )


def get_google_oauth_provider() -> GoogleOAuthProviderPort:
    return AuthlibGoogleOAuthProvider()


def get_google_sign_in_use_case(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> GoogleSignInUseCase:
    return GoogleSignInUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyAuditLog(db),
        AuthPasswordHasher(),
        get_issue_auth_session_use_case(db),
        SqlAlchemyEmailVerificationRepository(db),
        registration_notifier=get_public_registration_notifier(background_tasks, db),
    )


def get_verify_email_use_case(db: Session = Depends(get_db)) -> VerifyEmailUseCase:
    return VerifyEmailUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyEmailVerificationRepository(db),
        SqlAlchemyAuditLog(db),
        abuse_signal=get_registration_abuse_signal(db),
    )


def get_resend_verification_use_case(db: Session = Depends(get_db)) -> ResendVerificationUseCase:
    return ResendVerificationUseCase(
        SqlAlchemyUserRepository(db),
        SqlAlchemyEmailVerificationRepository(db),
        EmailVerificationMailer(),
        RedisRateLimiter(on_down=schedule_redis_down_alert),
        abuse_signal=get_registration_abuse_signal(db),
        verification_failure_alert=PushVerificationFailureAlert(),
    )
