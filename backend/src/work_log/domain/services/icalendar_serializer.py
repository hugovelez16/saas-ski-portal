"""Serializador iCalendar (RFC 5545) del feed de turnos (issue #128, seccion 4). Funcion pura, sin BD.

Solo escribe los campos del evento que el feed expone. Importes, duracion, extra_data y
calculation_snapshot no salen nunca del turno.

Los turnos con hora van en hora local de ZONA_HORARIA (Madrid, CET/CEST), con DTSTART y DTEND
TZID y un bloque VTIMEZONE en el calendario. Los turnos de dia completo van como VALUE=DATE.
"""

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta

from src.work_log.domain.entities.work_log import WorkLog

ZONA_HORARIA = "Europe/Madrid"

_CRLF = "\r\n"
_LIMITE_OCTETOS = 75
_LIMITE_CONTINUACION = 74  # el espacio inicial de cada continuacion ocupa un octeto


def escape_text(value: str) -> str:
    """Escapa un valor de texto iCalendar: barra, punto y coma, coma y saltos de linea."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
    )


def fold_line(line: str) -> str:
    """Pliega una linea de contenido a 75 octetos UTF-8 por trozo, sin partir caracteres multibyte."""
    if len(line.encode("utf-8")) <= _LIMITE_OCTETOS:
        return line

    trozos: list[str] = []
    actual = ""
    usados = 0
    limite = _LIMITE_OCTETOS
    for caracter in line:
        octetos = len(caracter.encode("utf-8"))
        if usados + octetos > limite:
            trozos.append(actual)
            actual = ""
            usados = 0
            limite = _LIMITE_CONTINUACION
        actual += caracter
        usados += octetos
    trozos.append(actual)
    return f"{_CRLF} ".join(trozos)


def _formato_utc(instante: datetime) -> str:
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    return instante.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _hora_local(dia: date, hora: time) -> str:
    return datetime.combine(dia, hora).strftime("%Y%m%dT%H%M%S")


def _lineas_vtimezone() -> list[str]:
    # Reglas fijas de CET/CEST. Cambiar ZONA_HORARIA exige cambiar tambien estas reglas.
    return [
        "BEGIN:VTIMEZONE",
        f"TZID:{ZONA_HORARIA}",
        "BEGIN:STANDARD",
        "DTSTART:19701025T030000",
        "TZOFFSETFROM:+0200",
        "TZOFFSETTO:+0100",
        "TZNAME:CET",
        "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
        "END:STANDARD",
        "BEGIN:DAYLIGHT",
        "DTSTART:19700329T020000",
        "TZOFFSETFROM:+0100",
        "TZOFFSETTO:+0200",
        "TZNAME:CEST",
        "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
        "END:DAYLIGHT",
        "END:VTIMEZONE",
    ]


def _etiqueta_tipo(turno: WorkLog, type_labels: Mapping[str, str] | None) -> str:
    if type_labels:
        etiqueta = type_labels.get(turno.type)
        if isinstance(etiqueta, str) and etiqueta.strip():
            return etiqueta
    return turno.type


def _lineas_evento(
    turno: WorkLog,
    dtstamp: str,
    type_labels: Mapping[str, str] | None = None,
) -> list[str]:
    lineas = ["BEGIN:VEVENT", f"UID:{turno.id}@saas-ski-portal", f"DTSTAMP:{dtstamp}"]
    if turno.start_time is not None:
        lineas.append(f"DTSTART;TZID={ZONA_HORARIA}:{_hora_local(turno.start_date, turno.start_time)}")
        if turno.end_time is not None:
            lineas.append(f"DTEND;TZID={ZONA_HORARIA}:{_hora_local(turno.end_date, turno.end_time)}")
    else:
        lineas.append(f"DTSTART;VALUE=DATE:{turno.start_date:%Y%m%d}")
        lineas.append(f"DTEND;VALUE=DATE:{turno.end_date + timedelta(days=1):%Y%m%d}")
    lineas.append(f"SUMMARY:{escape_text(_etiqueta_tipo(turno, type_labels))}")
    if turno.description:
        lineas.append(f"DESCRIPTION:{escape_text(turno.description)}")
    lineas.append("END:VEVENT")
    return lineas


def serialize_calendar(
    work_logs: list[WorkLog],
    *,
    calendar_name: str,
    now: datetime,
    type_labels: Mapping[str, str] | None = None,
) -> str:
    """Calendario VCALENDAR con un VEVENT por turno. Lineas en CRLF, incluida la ultima."""
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//saas-ski-portal//calendar-feed//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(calendar_name)}",
        f"X-WR-TIMEZONE:{ZONA_HORARIA}",
    ]
    lineas.extend(_lineas_vtimezone())
    dtstamp = _formato_utc(now)
    for turno in work_logs:
        lineas.extend(_lineas_evento(turno, dtstamp, type_labels))
    lineas.append("END:VCALENDAR")
    return "".join(f"{fold_line(linea)}{_CRLF}" for linea in lineas)
