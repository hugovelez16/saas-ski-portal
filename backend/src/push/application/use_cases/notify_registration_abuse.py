"""Caso de uso: aviso agrupado al PA por abuso de registro, verificacion o reenvio (issue #470).

Cuenta el evento por tipo y, solo si el contador alcanza el umbral sin cooldown activo, encola el aviso con el
numero exacto. Nunca lanza: un fallo del contador o de la cola no debe afectar a la peticion HTTP (fail-open).
"""

import logging

from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.domain.ports.abuse_counter_port import AbuseCounterPort

logger = logging.getLogger(__name__)


class NotifyRegistrationAbuseUseCase:
    def __init__(self, *, counter: AbuseCounterPort, enqueue: EnqueuePlatformAdminNotificationUseCase):
        self._counter = counter
        self._enqueue = enqueue

    async def execute(self, kind: str) -> None:
        try:
            count = self._counter.register(kind)
            if count:
                await self._enqueue.execute(kind=kind, count=count)
        except Exception:
            logger.exception("No se pudo avisar al PA del abuso de registro (%s)", kind)
