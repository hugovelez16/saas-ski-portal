"""Caso de uso del feed iCal (issue #128, seccion 4): token -> alcance -> turnos -> VCALENDAR.

Un token invalido o no resuelto devuelve None sin dar pistas de cual de las causas fue.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Callable
from datetime import UTC, date, datetime

from src.membership.domain.entities.calendar_feed_token import hash_calendar_feed_token
from src.work_log.domain.ports.calendar_feed_access_port import CalendarFeedAccessPort
from src.work_log.domain.ports.work_log_query_port import WorkLogQueryPort
from src.work_log.domain.services.icalendar_serializer import serialize_calendar
from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter

CALENDAR_FEED_MAX_EVENTS = 5000
_TOKEN_VALIDO = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _sumar_meses(dia: date, meses: int) -> date:
    """Suma meses a una fecha; si el dia no existe en el mes destino, usa el ultimo del mes."""
    indice = dia.year * 12 + (dia.month - 1) + meses
    anio, mes_base = divmod(indice, 12)
    mes = mes_base + 1
    ultimo = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, min(dia.day, ultimo))


def calendar_feed_range(today: date) -> tuple[date, date]:
    """Rango del feed: desde hoy menos 3 meses hasta hoy mas 12 meses."""
    return _sumar_meses(today, -3), _sumar_meses(today, 12)


def _type_labels(definitions: dict | None) -> dict[str, str]:
    """Mapa codigo -> etiqueta legible de worklog_definitions; descarta entradas sin label valido."""
    if not isinstance(definitions, dict):
        return {}
    labels: dict[str, str] = {}
    for code, definition in definitions.items():
        if not isinstance(definition, dict):
            continue
        label = definition.get("label")
        if label is not None and str(label).strip():
            labels[code] = str(label)
    return labels


class GetCalendarFeedUseCase:
    def __init__(
        self,
        access: CalendarFeedAccessPort,
        query: WorkLogQueryPort,
        clock: Callable[[], datetime] | None = None,
    ):
        self.access = access
        self.query = query
        self.clock = clock or (lambda: datetime.now(UTC))

    async def execute(self, raw_token: str) -> str | None:
        """Calendario iCalendar del token, o None si el token no es valido o no resuelve a un alcance activo."""
        if not _TOKEN_VALIDO.fullmatch(raw_token):
            return None

        scope = await self.access.resolve(hash_calendar_feed_token(raw_token))
        if scope is None:
            return None

        ahora = self.clock()
        inicio, fin = calendar_feed_range(ahora.date())
        filtro = WorkLogFilter(
            company_id=scope.company_id,
            user_id=scope.user_id,
            start_date=inicio,
            end_date=fin,
        )
        turnos = await self.query.list(filtro, 0, CALENDAR_FEED_MAX_EVENTS)
        definitions = await self.query.company_work_types(scope.company_id)
        return serialize_calendar(
            turnos,
            calendar_name=f"Turnos - {scope.company_name}",
            now=ahora,
            type_labels=_type_labels(definitions),
        )
