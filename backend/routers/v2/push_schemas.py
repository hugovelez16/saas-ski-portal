"""Esquemas de v2 de suscripciones Web Push (`/v2/push/*`, issue #96).

El usuario sale siempre del token: las claves de nivel superior que no estan en el contrato (p. ej.
user_id) se ignoran.
"""

from datetime import datetime

from pydantic import Field, field_validator
from src.push.domain.entities.push_subscription import validate_push_endpoint
from src.shared.domain.domain_exceptions import ValidationDomainException

from routers.v2.base_schemas import V2Model


class PushSubscriptionIn(V2Model):
    endpoint: str = Field(min_length=1, max_length=2048)
    p256dh: str = Field(min_length=1, max_length=255)
    auth: str = Field(min_length=1, max_length=255)

    @field_validator("endpoint")
    @classmethod
    def _validate_endpoint(cls, value: str) -> str:
        try:
            return validate_push_endpoint(value)
        except ValidationDomainException as exc:
            raise ValueError(exc.message) from exc


class PushSubscriptionCreatedOut(V2Model):
    id: str


class PushSubscriptionOut(V2Model):
    """Suscripcion para el listado: sin `p256dh` ni `auth`."""

    id: str
    user_agent: str | None
    created_at: datetime
    last_success_at: datetime | None
    disabled_at: datetime | None


class PushVapidKeyOut(V2Model):
    public_key: str


class PushTestResultOut(V2Model):
    sent: int
    failed: int
