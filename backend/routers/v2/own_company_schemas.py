"""Esquemas del alta y el renombrado de trabajos propios (#495): solo `name`."""

from uuid import UUID

from pydantic import ConfigDict, field_validator

from routers.v2 import company_fields
from routers.v2.base_schemas import V2Model


class CompanyNameIn(V2Model):
    """Cuerpo de `POST /v2/me/companies` y `PUT /v2/companies/{id}/name`: estricto, con `name` obligatorio de 1 a 120 caracteres."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    name: str

    @field_validator("name", mode="after")
    @classmethod
    def _normalize_name(cls, v: str) -> str:
        return company_fields.normalize_company_name(v)


class CompanyNameOut(V2Model):
    id: UUID
    name: str
