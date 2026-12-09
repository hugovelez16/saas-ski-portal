"""Caso de uso: generar los recordatorios de turno que empiezan dentro de REMINDER_MINUTES_BEFORE (issue #99).

Solo genera aviso si la empresa esta activa, tiene el modulo push vigente, esta en modo automatico, el usuario tiene push y
avisos de turno activados y no existe ya un recordatorio de ese turno. Repetir la ejecucion no duplica avisos.
El aviso caduca al empezar el turno (`expires_at`), lo que el despachador usa para descartarlo tarde.
"""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings
from src.push.domain.entities.notification_event import KIND_WORK_LOG_REMINDER, STATUS_PENDING, NotificationEvent
from src.push.domain.notification_policy import (
    MODE_AUTOMATICO,
    REMINDER_BODY,
    REMINDER_MINUTES_BEFORE,
    REMINDER_TITLE,
    WORK_LOG_NOTIFICATION_URL,
)
from src.push.domain.ports.broadcast_ports import PushModuleGuardPort
from src.push.domain.ports.notification_event_repository_port import NotificationEventRepositoryPort
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort
from src.push.domain.ports.push_preferences_repository_port import PushPreferencesRepositoryPort
from src.push.domain.ports.work_log_reminder_source_port import WorkLogReminderSourcePort


class GenerateWorkLogRemindersUseCase:
    def __init__(
        self,
        *,
        company_repo: CompanyRepositoryPort,
        source: WorkLogReminderSourcePort,
        preferences: PushPreferencesRepositoryPort,
        events: NotificationEventRepositoryPort,
        settings: NotificationSettingsRepositoryPort,
        module_guard: PushModuleGuardPort,
        now: Callable[[], datetime],
    ):
        self._company_repo = company_repo
        self._source = source
        self._preferences = preferences
        self._events = events
        self._settings = settings
        self._module_guard = module_guard
        self._now = now

    async def execute(self) -> list[str]:
        """Crea los recordatorios pendientes y devuelve sus ids (vacia si no hubo ninguno nuevo)."""
        now = self._now()
        upcoming = await self._source.list_starting_between(
            now, now + timedelta(minutes=REMINDER_MINUTES_BEFORE)
        )
        allowed_companies: dict[str, bool] = {}
        events: list[NotificationEvent] = []
        for row in upcoming:
            company_id = str(row.company_id)
            if company_id not in allowed_companies:
                allowed_companies[company_id] = await self._company_sends_reminders(company_id)
            if not allowed_companies[company_id]:
                continue
            user_id = str(row.user_id)
            prefs = await self._preferences.get(company_id, user_id)
            if prefs is None or not prefs.push_enabled or not prefs.push_work_logs:
                continue
            if await self._events.reminder_exists(company_id, user_id, row.starts_at_utc):
                continue
            events.append(_reminder(company_id, user_id, row.starts_at_utc, now))
        if not events:
            return []
        await self._events.add_all(events)
        return [event.id for event in events]

    async def _company_sends_reminders(self, company_id: str) -> bool:
        # Sin actor PA: una empresa suspendida o inexistente no genera recordatorios (R-ACC-19).
        company = await self._company_repo.get_by_id(company_id)
        if company is None or not company.is_active:
            return False
        if not await self._module_guard.company_has_push_module(company_id):
            return False
        settings: CompanyNotificationSettings | None = await self._settings.get(company_id)
        return settings is not None and settings.mode == MODE_AUTOMATICO


def _reminder(company_id: str, user_id: str, starts_at: datetime, now: datetime) -> NotificationEvent:
    return NotificationEvent(
        id=str(uuid.uuid4()),
        company_id=company_id,
        kind=KIND_WORK_LOG_REMINDER,
        target_user_id=user_id,
        title=REMINDER_TITLE,
        body=REMINDER_BODY.format(minutos=REMINDER_MINUTES_BEFORE),
        url=WORK_LOG_NOTIFICATION_URL,
        created_by=None,
        created_at=now,
        sent_at=None,
        status=STATUS_PENDING,
        attempts=0,
        expires_at=starts_at,
    )
