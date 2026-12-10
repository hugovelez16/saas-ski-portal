"""Caso de uso: crear y encolar los avisos de un alta, edicion o borrado de turnos (issue #97).

Reglas: no se avisa si la accion es en modo "ver como" (R-ACC-47), si el destinatario es quien actua, si la
empresa no es automatica (sin ajustes = manual) ni si la empresa esta suspendida salvo que actue el PA
(R-ACC-19). Los avisos se confirman antes de encolar, para que el despacho los vea desde su propia sesion.
Cualquier fallo se registra y no se propaga: la respuesta del turno no cambia.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.module.domain.plan_pricing import MADRID_TZ
from src.push.domain.entities.notification_event import STATUS_PENDING, NotificationEvent
from src.push.domain.notification_policy import (
    MODE_AUTOMATICO,
    WORK_LOG_NOTIFICATION_URL,
    render_template,
    templates_with_defaults,
)
from src.push.domain.ports.broadcast_ports import PushModuleGuardPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkLogNoticeItem:
    """Datos de un turno que basta para el aviso. Sin importes, tarifas ni descripcion."""

    target_user_id: str
    work_type: str
    start_date: date
    end_date: date
    start_time: time | None = None


class EnqueueWorkLogNotificationsUseCase:
    def __init__(
        self,
        *,
        company_repo: CompanyRepositoryPort,
        settings: NotificationSettingsRepositoryPort,
        events: NotificationEventRepositoryPort,
        queue: NotificationQueuePort,
        module_guard: PushModuleGuardPort,
    ):
        self._company_repo = company_repo
        self._settings = settings
        self._events = events
        self._queue = queue
        self._module_guard = module_guard

    async def execute(
        self,
        *,
        actor_user_id: str,
        company_id: str,
        kind: str,
        items: list[WorkLogNoticeItem],
        actor_is_platform_admin: bool,
        read_only_view: bool,
    ) -> list[str]:
        """Devuelve los ids de los avisos encolados (vacia si no hubo ninguno). Nunca lanza excepcion."""
        if read_only_view or not items:
            return []
        try:
            return await self._enqueue(
                actor_user_id=str(actor_user_id),
                company_id=str(company_id),
                kind=kind,
                items=items,
                actor_is_platform_admin=actor_is_platform_admin,
            )
        except Exception:
            logger.exception("No se pudieron encolar los avisos de turno de la empresa %s", company_id)
            return []

    async def _enqueue(
        self,
        *,
        actor_user_id: str,
        company_id: str,
        kind: str,
        items: list[WorkLogNoticeItem],
        actor_is_platform_admin: bool,
    ) -> list[str]:
        company = await self._company_repo.get_by_id(company_id)
        if company is None or (not company.is_active and not actor_is_platform_admin):
            return []
        # R-MOD-11: el modulo es de la empresa; el PA no queda exento aqui.
        if not await self._module_guard.company_has_push_module(company_id):
            return []
        settings = await self._settings.get(company_id)
        if settings is None or settings.mode != MODE_AUTOMATICO:
            return []

        templates = templates_with_defaults(settings.templates)[kind]
        now = datetime.now(UTC)
        events: list[NotificationEvent] = []
        for item in items:
            if str(item.target_user_id) == actor_user_id:
                continue
            values = {
                "empresa": company.name,
                "tipo": _type_label(company.worklog_definitions, item.work_type),
                "fecha_inicio": item.start_date.strftime("%d/%m/%Y"),
                "fecha_fin": item.end_date.strftime("%d/%m/%Y"),
            }
            events.append(
                NotificationEvent(
                    id=str(uuid.uuid4()),
                    company_id=company_id,
                    kind=kind,
                    target_user_id=str(item.target_user_id),
                    title=render_template(templates["title"], values),
                    body=render_template(templates["body"], values),
                    url=WORK_LOG_NOTIFICATION_URL,
                    created_by=actor_user_id,
                    created_at=now,
                    sent_at=None,
                    status=STATUS_PENDING,
                    attempts=0,
                    expires_at=_shift_start_utc(item),
                )
            )
        if not events:
            return []

        await self._events.add_all(events)
        event_ids = [event.id for event in events]
        self._queue.enqueue(event_ids)
        return event_ids


def _shift_start_utc(item: WorkLogNoticeItem) -> datetime:
    """Inicio del turno en UTC (fecha + hora en Europe/Madrid; sin hora, 00:00). Pasado ese instante el aviso caduca."""
    start_time = item.start_time or time(0, 0)
    return datetime.combine(item.start_date, start_time, tzinfo=MADRID_TZ).astimezone(UTC)


def _type_label(definitions: dict | None, work_type: str) -> str:
    definition = (definitions or {}).get(work_type) or {}
    return str(definition.get("label") or work_type)
