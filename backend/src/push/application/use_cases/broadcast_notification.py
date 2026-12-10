"""Caso de uso: difusion de un aviso del manager a todo el equipo o a una seleccion (issue #98, F3 push).

Orden: destinatarios (422 si alguno no es miembro activo o si no queda ninguno, sin crear nada), url relativa,
limite por hora (429),
y despues avisos `broadcast` por destinatario. La auditoria (actor, empresa y numero de destinatarios, sin texto)
se anade a la sesion antes de `add_all`, que confirma avisos y auditoria a la vez. Luego se encolan.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.push.domain.entities.notification_event import KIND_BROADCAST, STATUS_PENDING, NotificationEvent
from src.push.domain.notification_policy import (
    BROADCAST_URL,
    MSG_BROADCAST_LIMIT,
    MSG_BROADCAST_NO_RECIPIENTS,
    MSG_BROADCAST_RECIPIENT_NOT_MEMBER,
    validate_relative_url,
)
from src.push.domain.ports.broadcast_ports import BroadcastRateLimiterPort, BroadcastRecipientsPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.shared.domain.domain_exceptions import RateLimitExceededException, ValidationDomainException

RECIPIENTS_ALL = "all"


class BroadcastNotificationUseCase:
    def __init__(
        self,
        *,
        recipients: BroadcastRecipientsPort,
        rate_limiter: BroadcastRateLimiterPort,
        events: NotificationEventRepositoryPort,
        queue: NotificationQueuePort,
        audit_log: AuditLogPort,
    ):
        self._recipients = recipients
        self._rate_limiter = rate_limiter
        self._events = events
        self._queue = queue
        self._audit_log = audit_log

    async def execute(
        self,
        *,
        actor_id: Any,
        company_id: str,
        recipients: str | list[str],
        title: str,
        body: str,
        url: str | None = None,
    ) -> int:
        """Devuelve el numero de avisos creados (uno por destinatario)."""
        company_id = str(company_id)
        active = await self._recipients.active_member_ids(company_id)
        if recipients == RECIPIENTS_ALL:
            targets = sorted(active)
            mode = RECIPIENTS_ALL
        else:
            targets = list(dict.fromkeys(str(user_id) for user_id in recipients))
            if any(user_id not in active for user_id in targets):
                raise ValidationDomainException(MSG_BROADCAST_RECIPIENT_NOT_MEMBER)
            mode = "seleccion"
        if url is not None:
            validate_relative_url(url)
        if not targets:
            # 422 antes del limite: un envio vacio no consume cupo ni deja auditoria.
            raise ValidationDomainException(MSG_BROADCAST_NO_RECIPIENTS)
        if not await self._rate_limiter.allow(company_id):
            raise RateLimitExceededException(MSG_BROADCAST_LIMIT)

        now = datetime.now(UTC)
        created_by = str(actor_id)
        events = [
            NotificationEvent(
                id=str(uuid.uuid4()),
                company_id=company_id,
                kind=KIND_BROADCAST,
                target_user_id=user_id,
                title=title,
                body=body,
                url=url or BROADCAST_URL,
                created_by=created_by,
                created_at=now,
                sent_at=None,
                status=STATUS_PENDING,
                attempts=0,
            )
            for user_id in targets
        ]
        # Sin texto del mensaje: solo actor, empresa y numero de destinatarios.
        await self._audit_log.record(
            action=AuditAction.NOTIFICATION_BROADCAST,
            actor_id=actor_id,
            company_id=company_id,
            new_value={"recipient_count": len(events), "recipients": mode},
        )
        await self._events.add_all(events)
        self._queue.enqueue([event.id for event in events])
        return len(events)
