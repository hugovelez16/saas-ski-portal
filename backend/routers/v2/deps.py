"""Fabricas de repositorios y casos de uso de v2 a partir de la sesion de BD de la peticion.

La autorizacion no vive aqui: los routers de v2 reutilizan `routers.deps.require_company`,
`routers.deps.require_platform_admin` y `access_policy`.
"""

from functools import lru_cache

from database import get_db
from fastapi import Depends
from sqlalchemy.orm import Session
from src.access.application.use_cases.user.change_my_password import ChangeMyPasswordUseCase
from src.access.application.use_cases.user.create_user import CreateUserUseCase
from src.access.application.use_cases.user.get_my_profile import GetMyProfileUseCase
from src.access.application.use_cases.user.get_user import GetUserUseCase
from src.access.application.use_cases.user.list_users import ListUsersUseCase
from src.access.application.use_cases.user.reset_user_password import ResetUserPasswordUseCase
from src.access.application.use_cases.user.reset_user_two_factor import ResetUserTwoFactorUseCase
from src.access.application.use_cases.user.set_user_status import SetUserStatusUseCase
from src.access.application.use_cases.user.update_my_profile import UpdateMyProfileUseCase
from src.access.application.use_cases.user.update_user import UpdateUserUseCase
from src.access.infrastructure.security.auth_adapters import (
    AuthPasswordHasher,
    EmailUserMailer,
    RedisTwoFactorFailureStore,
)
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.assistant.application.ask_assistant import AskAssistantUseCase
from src.assistant.domain.assistant import AssistantPort, KnowledgeSourcePort
from src.assistant.domain.rate_limit import AssistantRateLimiterPort
from src.assistant.infrastructure.markdown_knowledge import build_knowledge_source
from src.assistant.infrastructure.provider import build_assistant
from src.assistant.infrastructure.rate_limiter import build_assistant_rate_limiter
from src.audit.application.use_cases.list_audit_actions import ListAuditActionsUseCase
from src.audit.application.use_cases.list_audit_logs import ListAuditLogsUseCase
from src.audit.application.use_cases.preview_audit_purge import PreviewAuditPurgeUseCase
from src.audit.application.use_cases.purge_audit_logs import PurgeAuditLogsUseCase
from src.audit.infrastructure.audit_query_repository import SqlAlchemyAuditQuery
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.application.use_cases.add_member import AddMemberUseCase
from src.membership.application.use_cases.check_member_limit import CheckMemberLimitUseCase
from src.membership.application.use_cases.get_active_membership import GetActiveMembershipUseCase
from src.membership.application.use_cases.get_user_membership_flags import GetUserMembershipFlagsUseCase
from src.membership.infrastructure.company_invitation_repository import SqlAlchemyCompanyInvitationRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.module.application.use_cases.create_module import CreateModuleUseCase
from src.module.application.use_cases.create_subscription import CreateSubscriptionUseCase
from src.module.application.use_cases.get_module import GetModuleUseCase
from src.module.application.use_cases.list_company_modules import ListCompanyModulesUseCase
from src.module.application.use_cases.list_company_plan_months import ListCompanyPlanMonthsUseCase
from src.module.application.use_cases.list_modules import ListModulesUseCase
from src.module.application.use_cases.list_subscriptions import ListSubscriptionsUseCase
from src.module.application.use_cases.set_company_plan_month import SetCompanyPlanMonthUseCase
from src.module.application.use_cases.update_module import UpdateModuleUseCase
from src.module.application.use_cases.update_subscription import UpdateSubscriptionUseCase
from src.module.infrastructure.company_monthly_usage_repository import SqlAlchemyCompanyMonthlyUsageRepository
from src.module.infrastructure.company_plan_month_repository import SqlAlchemyCompanyPlanMonthRepository
from src.module.infrastructure.module_repository import SqlAlchemyModuleRepository
from src.module.infrastructure.module_subscription_repository import SqlAlchemyModuleSubscriptionRepository
from src.support.application.use_cases.create_support_report import CreateSupportReportUseCase
from src.support.infrastructure.email_support_notifier import EmailSupportNotifier
from src.support.infrastructure.support_rate_limiter import RedisSupportRateLimiter
from src.support.infrastructure.support_report_repository import SqlAlchemySupportReportRepository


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


def get_monthly_usage_repository(db: Session = Depends(get_db)) -> SqlAlchemyCompanyMonthlyUsageRepository:
    return SqlAlchemyCompanyMonthlyUsageRepository(db)


def get_add_member_use_case(db: Session = Depends(get_db)) -> AddMemberUseCase:
    return AddMemberUseCase(
        SqlAlchemyCompanyRepository(db),
        SqlAlchemyCompanyMemberRepository(db),
        SqlAlchemyUserRepository(db),
        SqlAlchemyAuditLog(db),
        usage_repo=SqlAlchemyCompanyMonthlyUsageRepository(db),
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


# --- Modulos y suscripciones (#229) ---


def get_module_repository(db: Session = Depends(get_db)) -> SqlAlchemyModuleRepository:
    return SqlAlchemyModuleRepository(db)


def get_module_subscription_repository(db: Session = Depends(get_db)) -> SqlAlchemyModuleSubscriptionRepository:
    return SqlAlchemyModuleSubscriptionRepository(db)


def get_list_modules_use_case(module_repo=Depends(get_module_repository)) -> ListModulesUseCase:
    return ListModulesUseCase(module_repo)


def get_get_module_use_case(module_repo=Depends(get_module_repository)) -> GetModuleUseCase:
    return GetModuleUseCase(module_repo)


def get_create_module_use_case(module_repo=Depends(get_module_repository)) -> CreateModuleUseCase:
    return CreateModuleUseCase(module_repo)


def get_update_module_use_case(module_repo=Depends(get_module_repository)) -> UpdateModuleUseCase:
    return UpdateModuleUseCase(module_repo)


def get_list_company_modules_use_case(module_repo=Depends(get_module_repository)) -> ListCompanyModulesUseCase:
    return ListCompanyModulesUseCase(module_repo)


def get_list_subscriptions_use_case(
    sub_repo=Depends(get_module_subscription_repository),
) -> ListSubscriptionsUseCase:
    return ListSubscriptionsUseCase(sub_repo)


def get_create_subscription_use_case(
    module_repo=Depends(get_module_repository),
    sub_repo=Depends(get_module_subscription_repository),
    company_repo=Depends(get_company_repository),
) -> CreateSubscriptionUseCase:
    return CreateSubscriptionUseCase(module_repo, sub_repo, company_repo)


def get_update_subscription_use_case(
    module_repo=Depends(get_module_repository),
    sub_repo=Depends(get_module_subscription_repository),
) -> UpdateSubscriptionUseCase:
    return UpdateSubscriptionUseCase(module_repo, sub_repo)


# --- Meses del plan por empresa (#279) ---


def get_company_plan_month_repository(db: Session = Depends(get_db)) -> SqlAlchemyCompanyPlanMonthRepository:
    return SqlAlchemyCompanyPlanMonthRepository(db)


def get_list_company_plan_months_use_case(
    company_repo=Depends(get_company_repository),
    plan_month_repo=Depends(get_company_plan_month_repository),
) -> ListCompanyPlanMonthsUseCase:
    return ListCompanyPlanMonthsUseCase(company_repo, plan_month_repo)


def get_set_company_plan_month_use_case(
    company_repo=Depends(get_company_repository),
    plan_month_repo=Depends(get_company_plan_month_repository),
    audit_log=Depends(get_audit_log),
) -> SetCompanyPlanMonthUseCase:
    return SetCompanyPlanMonthUseCase(company_repo, plan_month_repo, audit_log)


# --- Auditoria (#234) ---


def get_audit_query(db: Session = Depends(get_db)) -> SqlAlchemyAuditQuery:
    return SqlAlchemyAuditQuery(db)


def get_list_audit_logs_use_case(query=Depends(get_audit_query)) -> ListAuditLogsUseCase:
    return ListAuditLogsUseCase(query)


def get_list_audit_actions_use_case(query=Depends(get_audit_query)) -> ListAuditActionsUseCase:
    return ListAuditActionsUseCase(query)


def get_preview_audit_purge_use_case(query=Depends(get_audit_query)) -> PreviewAuditPurgeUseCase:
    return PreviewAuditPurgeUseCase(query)


def get_purge_audit_logs_use_case(
    query=Depends(get_audit_query), audit_log=Depends(get_audit_log)
) -> PurgeAuditLogsUseCase:
    return PurgeAuditLogsUseCase(query, audit_log)


def get_assistant() -> AssistantPort:
    return build_assistant()


def get_assistant_rate_limiter() -> AssistantRateLimiterPort:
    return build_assistant_rate_limiter()


@lru_cache(maxsize=1)
def get_knowledge_source() -> KnowledgeSourcePort:
    """Fuente de documentacion del asistente. Se construye una vez por proceso (ya parsea sus ficheros)."""
    return build_knowledge_source()


def get_ask_assistant_use_case(
    assistant: AssistantPort = Depends(get_assistant),
    knowledge: KnowledgeSourcePort = Depends(get_knowledge_source),
) -> AskAssistantUseCase:
    return AskAssistantUseCase(assistant, knowledge)


def get_support_notifier() -> EmailSupportNotifier:
    return EmailSupportNotifier()


def get_support_rate_limiter() -> RedisSupportRateLimiter:
    return RedisSupportRateLimiter(limit=5, window_seconds=3600)


def get_create_support_report_use_case(
    db: Session = Depends(get_db),
    notifier=Depends(get_support_notifier),
    rate_limiter=Depends(get_support_rate_limiter),
) -> CreateSupportReportUseCase:
    return CreateSupportReportUseCase(SqlAlchemySupportReportRepository(db), notifier, rate_limiter)
