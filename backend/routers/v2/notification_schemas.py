"""Esquemas de v2 de las difusiones del manager, en snake_case (ADR-0008). Issue #98, F3 push.

`recipients` es "all" o una lista de user_id de la empresa, como maximo RECIPIENTS_MAX. `title` y `body` tienen los maximos de
`BROADCAST_TITLE_MAX` y `BROADCAST_BODY_MAX`. `url` es opcional; su forma (ruta relativa del propio sitio) se valida
en el dominio (`validate_relative_url`), que responde 422.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator
from src.push.domain.notification_policy import BROADCAST_BODY_MAX, BROADCAST_TITLE_MAX

from routers.v2.base_schemas import V2Model

RECIPIENTS_ALL: Literal["all"] = "all"
RECIPIENTS_MAX = 500


class BroadcastIn(V2Model):
    recipients: Literal["all"] | Annotated[list[UUID], Field(max_length=RECIPIENTS_MAX)]
    title: str = Field(min_length=1, max_length=BROADCAST_TITLE_MAX)
    body: str = Field(min_length=1, max_length=BROADCAST_BODY_MAX)
    url: str | None = Field(default=None, max_length=200)

    @field_validator("recipients")
    @classmethod
    def _lista_no_vacia(cls, value):
        if isinstance(value, list) and not value:
            raise ValueError("Indica al menos un destinatario o usa 'all'")
        return value


class BroadcastOut(V2Model):
    event_count: int
