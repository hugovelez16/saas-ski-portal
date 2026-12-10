"""Redaccion del token del feed iCal en los logs (issue #128, seccion 6).

El token del feed viaja en la ruta (/v2/calendar-feed/<token>.ics), asi que no puede aparecer en logs.
Sin BD ni dependencias fuera de la biblioteca estandar.
"""

import logging
import re

_RUTA_FEED = re.compile(r"((?:/api)?/v2/calendar-feed/)[^/?#]+")
_SUSTITUTO = r"\1[redacted]"
_POSICION_RUTA_ACCESS = 2  # uvicorn.access: (cliente, metodo, ruta, version HTTP, estado)


def redact_calendar_feed_path(path: str) -> str:
    """Sustituye el token de una ruta del feed por [redacted]. Otras rutas no cambian."""
    return _RUTA_FEED.sub(_SUSTITUTO, path)


class CalendarFeedTokenFilter(logging.Filter):
    """Reescribe la ruta de uvicorn.access. No descarta registros."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) > _POSICION_RUTA_ACCESS:
            ruta = args[_POSICION_RUTA_ACCESS]
            if isinstance(ruta, str):
                nuevos = list(args)
                nuevos[_POSICION_RUTA_ACCESS] = redact_calendar_feed_path(ruta)
                record.args = tuple(nuevos)
        return True


def install_log_redaction() -> None:
    """Anade el filtro al logger uvicorn.access una sola vez."""
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(filtro, CalendarFeedTokenFilter) for filtro in logger.filters):
        logger.addFilter(CalendarFeedTokenFilter())
