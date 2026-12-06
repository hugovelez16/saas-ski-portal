"""Reporte de soporte tal como lo maneja el dominio (ids en texto, fechas con zona UTC)."""

from dataclasses import dataclass
from datetime import datetime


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
