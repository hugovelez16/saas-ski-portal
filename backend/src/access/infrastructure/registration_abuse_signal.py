"""Adaptador de `RegistrationAbuseSignalPort` que delega en el caso de uso de avisos de abuso (issue #470)."""

import logging

from sqlalchemy.orm import Session

from src.access.domain.ports.registration_abuse_signal_port import RegistrationAbuseSignalPort
from src.push.application.use_cases.notify_registration_abuse import NotifyRegistrationAbuseUseCase
from src.push.domain.entities.notification_event import (
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
)

logger = logging.getLogger(__name__)


class PushRegistrationAbuseSignal(RegistrationAbuseSignalPort):
    def __init__(self, db: Session, use_case: NotifyRegistrationAbuseUseCase):
        self._db = db
        self._use_case = use_case

    async def disposable_blocked(self) -> None:
        await self._notify(KIND_PA_REGISTER_DISPOSABLE_BLOCKED)

    async def rate_limited(self) -> None:
        await self._notify(KIND_PA_REGISTER_RATE_LIMITED)

    async def verification_failed(self) -> None:
        await self._notify(KIND_PA_VERIFY_EMAIL_ABUSE)

    async def _notify(self, kind: str) -> None:
        try:
            await self._use_case.execute(kind)
        except Exception:
            logger.exception("No se pudo avisar al PA del abuso de registro (%s)", kind)
            self._db.rollback()
