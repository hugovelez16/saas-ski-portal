"""Esquemas de v2 del feed iCal por membresia (`/v2/me/calendar-feed`, issue #128).

El token en claro solo sale en la respuesta del POST. El GET de estado nunca devuelve token ni hash.
"""

from datetime import datetime

from routers.v2.base_schemas import V2Model


class CalendarFeedStatusOut(V2Model):
    active: bool
    created_at: datetime | None = None


class CalendarFeedCreatedOut(V2Model):
    token: str
    url_path: str
    created_at: datetime
