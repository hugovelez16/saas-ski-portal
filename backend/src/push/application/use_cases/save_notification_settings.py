"""Caso de uso: guardar los ajustes de avisos de turno de una empresa (issue #97).

Valida las plantillas (variables permitidas, sin importes) y registra `notification_settings.updated` en la
misma transaccion que el guardado: la auditoria se anade antes del `save`, que confirma ambos.
"""

from datetime import UTC, datetime
from typing import Any

from audit import AuditAction

from src.audit.domain.ports.audit_port import AuditLogPort
from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings
from src.push.domain.notification_policy import MODES, templates_with_defaults, validate_templates
from src.push.domain.ports.notification_settings_repository_port import NotificationSettingsRepositoryPort
from src.shared.domain.domain_exceptions import ValidationDomainException

MSG_MODE_INVALID = "El modo de avisos debe ser automatico o manual"


class SaveNotificationSettingsUseCase:
    def __init__(self, *, settings: NotificationSettingsRepositoryPort, audit_log: AuditLogPort):
        self._settings = settings
        self._audit_log = audit_log

    async def execute(
        self,
        *,
        actor_id: Any,
        company_id: str,
        mode: str,
        email_fallback: bool,
        templates: dict,
    ) -> CompanyNotificationSettings:
        if mode not in MODES:
            raise ValidationDomainException(MSG_MODE_INVALID)
        validate_templates(templates)

        company_id = str(company_id)
        current = await self._settings.get(company_id)
        previous = current or CompanyNotificationSettings(company_id=company_id)
        updated = CompanyNotificationSettings(
            company_id=company_id,
            mode=mode,
            email_fallback=email_fallback,
            templates={kind: {"title": text["title"], "body": text["body"]} for kind, text in templates.items()},
            updated_by=str(actor_id),
            updated_at=datetime.now(UTC),
        )
        await self._audit_log.record(
            action=AuditAction.NOTIFICATION_SETTINGS_UPDATED,
            actor_id=actor_id,
            company_id=company_id,
            old_value=_snapshot(previous),
            new_value=_snapshot(updated),
        )
        return await self._settings.save(updated)


def _snapshot(settings: CompanyNotificationSettings) -> dict:
    return {
        "mode": settings.mode,
        "email_fallback": settings.email_fallback,
        "templates": templates_with_defaults(settings.templates),
    }
