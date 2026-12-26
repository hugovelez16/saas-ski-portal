"""Caso de uso: aviso al PA por alta publica con rafagas agrupadas (issue #469, seccion B).

Consulta las altas de la ventana BURST_WINDOW, aplica la politica de rafagas (BURST_LIMIT es el numero de altas)
y encola como mucho un aviso `pa_user_registered` (individual o resumen). Quien llama debe ejecutarlo tras
confirmar el alta.
"""

from collections.abc import Callable
from datetime import datetime

from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.domain.entities.notification_event import KIND_PA_USER_REGISTERED
from src.push.domain.ports.registration_activity_port import RegistrationActivityPort
from src.push.domain.registration_burst_policy import BURST_WINDOW, decide_registration_notice


class NotifyPublicRegistrationUseCase:
    def __init__(
        self,
        *,
        activity: RegistrationActivityPort,
        enqueue: EnqueuePlatformAdminNotificationUseCase,
        now: Callable[[], datetime],
    ):
        self._activity = activity
        self._enqueue = enqueue
        self._now = now

    async def execute(self) -> None:
        since = self._now() - BURST_WINDOW
        recent_count = await self._activity.count_registrations_since(since)
        summary_sent = await self._activity.summary_sent_since(since)
        send, count = decide_registration_notice(recent_count, summary_sent)
        if send:
            await self._enqueue.execute(kind=KIND_PA_USER_REGISTERED, count=count)
