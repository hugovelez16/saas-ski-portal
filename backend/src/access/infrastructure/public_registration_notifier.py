"""Adaptador de `PublicRegistrationNotifierPort` que delega en el caso de uso de push (issue #469, seccion D)."""

import logging

from sqlalchemy.orm import Session

from src.access.domain.ports.public_registration_notifier_port import PublicRegistrationNotifierPort
from src.push.application.use_cases.notify_public_registration import NotifyPublicRegistrationUseCase

logger = logging.getLogger(__name__)


class PushPublicRegistrationNotifier(PublicRegistrationNotifierPort):
    def __init__(self, db: Session, use_case: NotifyPublicRegistrationUseCase):
        self._db = db
        self._use_case = use_case

    async def notify(self) -> None:
        try:
            await self._use_case.execute()
        except Exception:
            logger.exception("No se pudo avisar al PA del alta publica")
            self._db.rollback()
