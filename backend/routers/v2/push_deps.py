"""Fabricas del repositorio, el emisor y los casos de uso de Web Push (issue #96)."""

from database import get_db
from fastapi import Depends
from src.push.application.use_cases.list_push_subscriptions import ListPushSubscriptionsUseCase
from src.push.application.use_cases.send_test_push import SendTestPushUseCase
from src.push.application.use_cases.subscribe_push import SubscribePushUseCase
from src.push.application.use_cases.unsubscribe_push import UnsubscribePushUseCase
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
