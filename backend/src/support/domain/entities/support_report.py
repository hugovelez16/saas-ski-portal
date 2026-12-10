"""Reporte de soporte tal como lo maneja el dominio (ids en texto, fechas con zona UTC)."""

from dataclasses import dataclass
from datetime import datetime

VALID_SUPPORT_REPORT_TYPES = ("manual", "error")
VALID_SUPPORT_REPORT_STATUSES = ("nuevo", "resuelto")


@dataclass
class SupportReport:
    id: str
    user_id: str
    company_id: str | None
    type: str
    subject: str | None
    description: str | None
    url: str | None
    technical_detail: dict | None
    user_agent: str | None
    status: str
    created_at: datetime


@dataclass
class SupportReportView:
    """Vista de lectura de un reporte con correo del autor y nombre de empresa."""

    id: str
    user_id: str
    user_email: str | None
    company_id: str | None
    company_name: str | None
    type: str
    subject: str | None
    description: str | None
    url: str | None
    technical_detail: dict | None
    user_agent: str | None
    status: str
    created_at: datetime
