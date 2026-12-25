"""Esquemas del endpoint de tipos de turno de empresa (#466): solo `worklog_definitions`, en entrada y salida."""

from typing import Any

from contracts import WorklogDefinitions
from pydantic import ConfigDict, field_validator

from routers.v2 import company_fields
from routers.v2.base_schemas import V2Model


class CompanyWorklogDefinitionsIn(V2Model):
    """Cuerpo de `PUT /v2/companies/{id}/worklog-definitions`: estricto y con `worklog_definitions` obligatorio."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    worklog_definitions: WorklogDefinitions

    @field_validator("worklog_definitions", mode="before")
    @classmethod
    def _limit_json(cls, v: Any) -> Any:
        return company_fields.limit_company_json(v)


class CompanyWorklogDefinitionsOut(V2Model):
    worklog_definitions: dict[str, Any] = {}
