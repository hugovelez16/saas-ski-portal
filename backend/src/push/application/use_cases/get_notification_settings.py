"""Caso de uso: leer los ajustes de avisos de turno de una empresa (issue #97).

Sin fila guardada, la empresa esta en modo manual, sin email de respaldo y con las plantillas por defecto.
"""

from dataclasses import replace

from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings
from src.push.domain.notification_policy import MODE_MANUAL, templates_with_defaults
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort


class GetNotificationSettingsUseCase:
    def __init__(self, settings: NotificationSettingsRepositoryPort):
        self._settings = settings

    async def execute(self, *, company_id: str) -> CompanyNotificationSettings:
        found = await self._settings.get(str(company_id))
        if found is None:
            return CompanyNotificationSettings(
                company_id=str(company_id),
                mode=MODE_MANUAL,
                email_fallback=False,
                templates=templates_with_defaults(None),
            )
        return replace(found, templates=templates_with_defaults(found.templates))
