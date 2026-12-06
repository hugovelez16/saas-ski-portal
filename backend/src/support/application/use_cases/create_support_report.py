"""Caso de uso: registrar un reporte de soporte y notificarlo (issue #59)."""

import logging
import uuid
from datetime import UTC, datetime

from src.shared.domain.domain_exceptions import RateLimitExceededException, ValidationDomainException
from src.support.domain.entities.support_report import SupportReport
from src.support.domain.ports.support_notifier_port import SupportNotifierPort
from src.support.domain.ports.support_rate_limiter_port import SupportRateLimiterPort
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort

logger = logging.getLogger(__name__)


def _clean(text: str | None) -> str | None:
    """Quita espacios sobrantes; el texto vacio se trata como ausente."""
    if text is None:
        return None
    stripped = text.strip()
    return stripped or None


class CreateSupportReportUseCase:
    def __init__(
        self,
        repository: SupportReportRepositoryPort,
        notifier: SupportNotifierPort,
        rate_limiter: SupportRateLimiterPort,
    ):
        self._repository = repository
        self._notifier = notifier
        self._rate_limiter = rate_limiter

    async def execute(
        self,
        *,
        user_id: str,
        reporter_email: str,
        company_id: str | None,
        type: str,
        subject: str | None,
        description: str | None,
        url: str | None,
        technical_detail: dict | None,
        user_agent: str | None,
    ) -> str:
        subject = _clean(subject)
        description = _clean(description)
        if type == "manual" and (subject is None or description is None):
            raise ValidationDomainException("El reporte manual requiere asunto y descripcion")
        if not await self._rate_limiter.allow(user_id):
            raise RateLimitExceededException("Has alcanzado el limite de reportes de soporte. Intentalo mas tarde")

        report = SupportReport(
            id=str(uuid.uuid4()),
            user_id=user_id,
            company_id=company_id,
            type=type,
            subject=subject,
            description=description,
            url=url,
            technical_detail=technical_detail,
            user_agent=user_agent,
            status="nuevo",
            created_at=datetime.now(UTC),
        )
        saved = await self._repository.add(report)
        try:
            await self._notifier.notify(saved, reporter_email)
        except Exception:
            logger.exception("No se pudo notificar el reporte de soporte %s", saved.id)
        return saved.id
