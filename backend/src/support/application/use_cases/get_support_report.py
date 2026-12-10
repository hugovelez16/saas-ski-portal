"""Caso de uso: consultar el detalle de un reporte de soporte (issue #359)."""

from src.shared.domain.domain_exceptions import EntityNotFoundException
from src.support.domain.entities.support_report import SupportReportView
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class GetSupportReportUseCase:
    def __init__(self, repository: SupportReportRepositoryPort):
        self._repository = repository

    async def execute(self, report_id: str) -> SupportReportView:
        report = await self._repository.get_by_id(report_id)
        if report is None:
            raise EntityNotFoundException("Reporte de soporte no encontrado")
        return report
