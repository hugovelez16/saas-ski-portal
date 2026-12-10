"""Esquemas de v2 de reportes de soporte (`POST /v2/support/reports`, issue #59).

Las claves de nivel superior que no estan en el contrato (p. ej. user_id o company_id) se ignoran: el
usuario y la empresa salen siempre del token.
"""

import json
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from routers.v2.base_schemas import V2Model

MAX_TECHNICAL_DETAIL_BYTES = 4096


class TechnicalDetailIn(V2Model):
    model_config = ConfigDict(extra="forbid")

    endpoint: str | None = Field(default=None, max_length=500)
    method: str | None = Field(default=None, max_length=10)
    status: int | None = None
    message: str | None = Field(default=None, max_length=1000)
    request_id: str | None = Field(default=None, max_length=64)


class SupportReportIn(V2Model):
    type: Literal["manual", "error"]
    subject: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    url: str | None = Field(default=None, max_length=2000)
    technical_detail: TechnicalDetailIn | None = None

    @model_validator(mode="after")
    def _validate_por_tipo(self):
        if self.type == "manual":
            if not (self.subject or "").strip() or not (self.description or "").strip():
                raise ValueError("Un reporte manual requiere asunto y descripcion")
            if self.technical_detail is not None:
                raise ValueError("technical_detail solo se admite en reportes de tipo error")
        if self.technical_detail is not None:
            size = len(json.dumps(self.technical_detail.model_dump(exclude_none=True)).encode())
            if size > MAX_TECHNICAL_DETAIL_BYTES:
                raise ValueError(f"technical_detail supera {MAX_TECHNICAL_DETAIL_BYTES} bytes")
        return self


class SupportReportCreatedOut(V2Model):
    id: str


class SupportReportItemOut(V2Model):
    id: UUID
    user_id: UUID
    user_email: str | None = None
    company_id: UUID | None = None
    company_name: str | None = None
    type: Literal["manual", "error"]
    subject: str | None = None
    description: str | None = None
    url: str | None = None
    technical_detail: dict[str, Any] | None = None
    user_agent: str | None = None
    status: Literal["nuevo", "resuelto"]
    created_at: datetime


class SupportReportPageOut(V2Model):
    total: int
    items: list[SupportReportItemOut]


class SupportReportStatusIn(V2Model):
    status: Literal["nuevo", "resuelto"]
