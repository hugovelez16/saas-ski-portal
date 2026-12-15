"""Fabricas del repositorio, el emisor y los casos de uso de Web Push (issue #96), de avisos de turno (issue #97),
de difusiones (issue #98) y de preferencias push (issue #99)."""

from datetime import UTC, datetime

from database import get_db
from fastapi import BackgroundTasks, Depends
from src.audit.infrastructure.audit_repository import SqlAlchemyAuditLog
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.push.application.use_cases.broadcast_notification import BroadcastNotificationUseCase
from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.application.use_cases.enqueue_work_log_notifications import EnqueueWorkLogNotificationsUseCase
from src.push.application.use_cases.get_admin_notification_preferences import (
    GetAdminNotificationPreferencesUseCase,
)
from src.push.application.use_cases.get_notification_settings import GetNotificationSettingsUseCase
from src.push.application.use_cases.get_notification_stats import GetNotificationStatsUseCase
from src.push.application.use_cases.get_push_preferences import GetPushPreferencesUseCase
from src.push.application.use_cases.list_push_subscriptions import ListPushSubscriptionsUseCase
from src.push.application.use_cases.save_admin_notification_preferences import (
    SaveAdminNotificationPreferencesUseCase,
)
from src.push.application.use_cases.save_notification_settings import SaveNotificationSettingsUseCase
from src.push.application.use_cases.save_push_preferences import SavePushPreferencesUseCase
from src.push.application.use_cases.send_test_push import SendTestPushUseCase
from src.push.application.use_cases.subscribe_push import SubscribePushUseCase
from src.push.application.use_cases.unsubscribe_push import UnsubscribePushUseCase
from src.push.infrastructure.admin_notification_preferences_repository import (
    SqlAlchemyAdminNotificationPreferencesRepository,
)
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue
from src.push.infrastructure.broadcast_adapters import (
    RedisBroadcastRateLimiter,
    SqlAlchemyBroadcastRecipients,
    SqlAlchemyPushModuleGuard,
)
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.notification_settings_repository import SqlAlchemyNotificationSettingsRepository
from src.push.infrastructure.notification_stats_repository import SqlAlchemyNotificationStatsRepository
from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients
from src.push.infrastructure.push_preferences_repository import SqlAlchemyPushPreferencesRepository
from src.push.infrastructure.push_subscription_repository import SqlAlchemyPushSubscriptionRepository
from src.push.infrastructure.webpush_sender import WebPushSender


def get_push_subscription_repository(db=Depends(get_db)) -> SqlAlchemyPushSubscriptionRepository:
    return SqlAlchemyPushSubscriptionRepository(db)


def get_push_sender() -> WebPushSender:
    return WebPushSender()


def get_subscribe_push_use_case(repo=Depends(get_push_subscription_repository)) -> SubscribePushUseCase:
    return SubscribePushUseCase(repo)


def get_unsubscribe_push_use_case(repo=Depends(get_push_subscription_repository)) -> UnsubscribePushUseCase:
    return UnsubscribePushUseCase(repo)


def get_list_push_subscriptions_use_case(
    repo=Depends(get_push_subscription_repository),
) -> ListPushSubscriptionsUseCase:
    return ListPushSubscriptionsUseCase(repo)


def get_send_test_push_use_case(
    repo=Depends(get_push_subscription_repository),
    sender=Depends(get_push_sender),
) -> SendTestPushUseCase:
    return SendTestPushUseCase(repo, sender)


# --- Avisos de turno (issue #97) ---


def get_notification_event_repository(db=Depends(get_db)) -> SqlAlchemyNotificationEventRepository:
    return SqlAlchemyNotificationEventRepository(db)


def get_notification_settings_repository(db=Depends(get_db)) -> SqlAlchemyNotificationSettingsRepository:
    return SqlAlchemyNotificationSettingsRepository(db)


def get_enqueue_work_log_notifications_use_case(
    background_tasks: BackgroundTasks,
    db=Depends(get_db),
) -> EnqueueWorkLogNotificationsUseCase:
    return EnqueueWorkLogNotificationsUseCase(
        company_repo=SqlAlchemyCompanyRepository(db),
        settings=SqlAlchemyNotificationSettingsRepository(db),
        events=SqlAlchemyNotificationEventRepository(db),
        queue=BackgroundTasksQueue(background_tasks),
        module_guard=SqlAlchemyPushModuleGuard(db),
    )


# --- Difusiones del manager (issue #98) ---


def get_broadcast_notification_use_case(
    background_tasks: BackgroundTasks,
    db=Depends(get_db),
) -> BroadcastNotificationUseCase:
    return BroadcastNotificationUseCase(
        recipients=SqlAlchemyBroadcastRecipients(db),
        rate_limiter=RedisBroadcastRateLimiter(),
        events=SqlAlchemyNotificationEventRepository(db),
        queue=BackgroundTasksQueue(background_tasks),
        audit_log=SqlAlchemyAuditLog(db),
    )


def get_get_notification_settings_use_case(
    repo=Depends(get_notification_settings_repository),
) -> GetNotificationSettingsUseCase:
    return GetNotificationSettingsUseCase(repo)


def get_notification_stats_repository(db=Depends(get_db)) -> SqlAlchemyNotificationStatsRepository:
    return SqlAlchemyNotificationStatsRepository(db)


def get_get_notification_stats_use_case(
    db=Depends(get_db),
    stats=Depends(get_notification_stats_repository),
) -> GetNotificationStatsUseCase:
    return GetNotificationStatsUseCase(SqlAlchemyCompanyRepository(db), stats)


def get_save_notification_settings_use_case(
    db=Depends(get_db),
    repo=Depends(get_notification_settings_repository),
) -> SaveNotificationSettingsUseCase:
    return SaveNotificationSettingsUseCase(settings=repo, audit_log=SqlAlchemyAuditLog(db))


# --- Preferencias push por usuario (issue #99) ---


def get_push_preferences_repository(db=Depends(get_db)) -> SqlAlchemyPushPreferencesRepository:
    return SqlAlchemyPushPreferencesRepository(db)


def get_get_push_preferences_use_case(
    repo=Depends(get_push_preferences_repository),
) -> GetPushPreferencesUseCase:
    return GetPushPreferencesUseCase(repo)


def get_save_push_preferences_use_case(
    repo=Depends(get_push_preferences_repository),
) -> SavePushPreferencesUseCase:
    return SavePushPreferencesUseCase(preferences=repo, now=lambda: datetime.now(UTC))


# --- Avisos de plataforma para el administrador de plataforma (issue #467) ---


def get_admin_notification_preferences_repository(
    db=Depends(get_db),
) -> SqlAlchemyAdminNotificationPreferencesRepository:
    return SqlAlchemyAdminNotificationPreferencesRepository(db)


def get_get_admin_notification_preferences_use_case(
    repo=Depends(get_admin_notification_preferences_repository),
) -> GetAdminNotificationPreferencesUseCase:
    return GetAdminNotificationPreferencesUseCase(preferences=repo)


def get_save_admin_notification_preferences_use_case(
    repo=Depends(get_admin_notification_preferences_repository),
) -> SaveAdminNotificationPreferencesUseCase:
    return SaveAdminNotificationPreferencesUseCase(preferences=repo, now=lambda: datetime.now(UTC))


def get_enqueue_platform_admin_notification_use_case(
    background_tasks: BackgroundTasks,
    db=Depends(get_db),
) -> EnqueuePlatformAdminNotificationUseCase:
    return EnqueuePlatformAdminNotificationUseCase(
        recipients=SqlAlchemyPlatformAdminRecipients(db),
        events=SqlAlchemyNotificationEventRepository(db),
        queue=BackgroundTasksQueue(background_tasks),
        now=lambda: datetime.now(UTC),
    )
