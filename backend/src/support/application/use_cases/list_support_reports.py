"""Caso de uso: listar reportes de soporte paginados para administracion (issue #359)."""

from src.shared.domain.domain_exceptions import ValidationDomainException
from src.support.domain.entities.support_report import (
    VALID_SUPPORT_REPORT_STATUSES,
    VALID_SUPPORT_REPORT_TYPES,
    SupportReportView,
)
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class ListSupportReportsUseCase:
    def __init__(self, repository: SupportReportRepositoryPort):
        self._repository = repository

    async def execute(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[SupportReportView]]:
        if status is not None and status not in VALID_SUPPORT_REPORT_STATUSES:
            raise ValidationDomainException("Estado de reporte invalido")
        if type is not None and type not in VALID_SUPPORT_REPORT_TYPES:
            raise ValidationDomainException("Tipo de reporte invalido")
        if limit < 1 or limit > 200:
            raise ValidationDomainException("limit debe estar entre 1 y 200")
        if offset < 0:
            raise ValidationDomainException("offset no puede ser negativo")
        return await self._repository.list_reports(
            status=status,
            type=type,
            limit=limit,
            offset=offset,
        )
