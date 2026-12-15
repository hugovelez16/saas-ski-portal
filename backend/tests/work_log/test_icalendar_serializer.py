"""Serializador iCalendar del feed de turnos (issue #128, seccion 4). Funcion pura, sin BD."""

import calendar
import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.services import icalendar_serializer as serializer
from src.work_log.domain.services.icalendar_serializer import escape_text, fold_line, serialize_calendar

AHORA = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)
SUFIJO_UID = "@saas-ski-portal"
# Zona esperada por el contrato de #465. El test no importa ZONA_HORARIA para que la falta de
# implementacion falle como AssertionError y no como error de importacion.
_ZONA = "Europe/Madrid"
_OFFSET_RE = re.compile(r"^([+-])(\d{2})(\d{2})$")


def _turno(**overrides) -> WorkLog:
    datos = {
        "user_id": str(uuid.uuid4()),
        "type": "particular",
        "start_date": date(2026, 12, 10),
        "end_date": date(2026, 12, 10),
        "id": str(uuid.uuid4()),
        "start_time": time(9, 0),
        "end_time": time(11, 0),
    }
    datos.update(overrides)
    return WorkLog(**datos)


def _serializar(*turnos: WorkLog, nombre: str = "Turnos", type_labels: dict[str, str] | None = None) -> str:
    return serialize_calendar(list(turnos), calendar_name=nombre, now=AHORA, type_labels=type_labels)


def _lineas(body: str) -> list[str]:
    return body.split("\r\n")


# ---------------------------------------------------------------- cabecera, pie y finales de linea


def test_cabecera_y_pie_del_calendario():
    """R-ACC-98, #128 (seccion 4): cabecera fija con X-WR-CALNAME escapado y pie END:VCALENDAR.

    #465: tras X-WR-CALNAME va X-WR-TIMEZONE con la zona del calendario.
    """
    body = _serializar(nombre="Turnos, Ana; test")
    lineas = _lineas(body)

    assert lineas[0] == "BEGIN:VCALENDAR"
    assert "VERSION:2.0" in lineas
    assert "PRODID:-//saas-ski-portal//calendar-feed//ES" in lineas
    assert "CALSCALE:GREGORIAN" in lineas
    assert "METHOD:PUBLISH" in lineas
    assert "X-WR-CALNAME:Turnos\\, Ana\\; test" in lineas
    assert f"X-WR-TIMEZONE:{_ZONA}" in lineas
    assert "END:VCALENDAR" in lineas


def test_crlf_en_todas_las_lineas_y_al_final():
    """R-ACC-98, #128 (seccion 4): todas las lineas acaban en CRLF, incluida la ultima, y no hay LF sueltos."""
    body = _serializar(_turno(description="x" * 200))

    assert body.endswith("\r\n")
    assert body.count("\n") == body.count("\r\n")
    assert body.count("\r") == body.count("\r\n")


def test_ninguna_linea_supera_75_octetos():
    """R-ACC-98, #128 (seccion 4): el plegado corta cada linea fisica a 75 octetos como maximo."""
    body = _serializar(_turno(description="Turno de " + "ñ" * 120 + " y " + "a" * 90))

    for linea in _lineas(body):
        if linea:
            assert len(linea.encode("utf-8")) <= 75, linea


def test_plegado_no_parte_caracteres_multibyte_y_unfold_recupera_el_texto():
    """R-ACC-98, #128 (seccion 4): cada trozo es UTF-8 valido por si solo; quitar CRLF+espacio recupera el texto."""
    texto = "ñ" * 60
    plegada = fold_line(f"DESCRIPTION:{texto}")

    for trozo in plegada.encode("utf-8").split(b"\r\n"):
        trozo.decode("utf-8")  # levanta UnicodeDecodeError si se partio un caracter
    assert plegada.replace("\r\n ", "") == f"DESCRIPTION:{texto}"
    assert all(len(t.encode("utf-8")) <= 75 for t in plegada.split("\r\n"))


def test_plegado_de_linea_corta_no_altera_el_texto():
    """R-ACC-98, #128 (seccion 4): una linea de hasta 75 octetos no se pliega."""
    assert fold_line("SUMMARY:particular") == "SUMMARY:particular"


# ---------------------------------------------------------------- escape


def test_escape_de_coma_punto_y_coma_barra_y_saltos_de_linea():
    """R-ACC-98, #128 (seccion 4): escapa\\, ; y coma, y convierte cualquier salto de linea en \\n literal."""
    assert escape_text("a,b;c\\d\ne") == r"a\,b\;c\\d\ne"
    assert escape_text("x\r\ny") == r"x\ny"
    assert escape_text("x\ry") == r"x\ny"


# ---------------------------------------------------------------- DTSTART / DTEND


def test_turno_con_hora_usa_dtstart_y_dtend_con_tzid():
    """R-ACC-98, #128 (seccion 4), #465: con hora, DTSTART y DTEND llevan TZID=Europe/Madrid (sin Z ni flotante)."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 10), start_time=time(9, 0), end_time=time(13, 30))
    )
    lineas = _lineas(body)

    assert f"DTSTART;TZID={_ZONA}:20261210T090000" in lineas
    assert f"DTEND;TZID={_ZONA}:20261210T133000" in lineas
    assert not any(linea.startswith("DTSTART") and "VALUE=DATE" in linea for linea in lineas)
    # El DTSTART sin parametros solo es legal dentro de VTIMEZONE (RFC 5545 3.6.5); en el VEVENT no.
    evento = lineas[lineas.index("BEGIN:VEVENT") : lineas.index("END:VEVENT")]
    assert not any(linea.startswith("DTSTART:") or linea.startswith("DTEND:") for linea in evento)


def test_turno_que_cruza_medianoche_usa_la_fecha_de_fin():
    """R-ACC-98, #128 (seccion 4), #465: DTEND usa end_date + end_time, con TZID."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 11), start_time=time(22, 0), end_time=time(2, 0))
    )

    assert f"DTSTART;TZID={_ZONA}:20261210T220000" in _lineas(body)
    assert f"DTEND;TZID={_ZONA}:20261211T020000" in _lineas(body)


def test_turno_sin_hora_usa_value_date_y_dtend_al_dia_siguiente():
    """R-ACC-98, #128 (seccion 4): sin hora, VALUE=DATE y DTEND = end_date + 1 dia."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 12), start_time=None, end_time=None)
    )
    lineas = _lineas(body)

    assert "DTSTART;VALUE=DATE:20261210" in lineas
    assert "DTEND;VALUE=DATE:20261213" in lineas


def test_turno_con_hora_de_inicio_sin_hora_de_fin_no_tiene_dtend():
    """R-ACC-98, #128 (seccion 4), #465: sin end_time no se escribe DTEND; DTSTART lleva TZID."""
    body = _serializar(_turno(start_time=time(9, 0), end_time=None))
    lineas = _lineas(body)

    assert f"DTSTART;TZID={_ZONA}:20261210T090000" in lineas
    assert not any(linea.startswith("DTEND") for linea in lineas)


# ---------------------------------------------------------------- campos del evento


def test_uid_estable_dtstamp_summary_y_description():
    """R-ACC-98, #128 (seccion 4): UID <id>@saas-ski-portal, DTSTAMP UTC, SUMMARY del tipo, DESCRIPTION si existe."""
    turno = _turno(id="6f1c2a4e-0000-4000-8000-00000000abcd", type="clases, grupo", description="Grupo A, nivel 2")
    body = _serializar(turno)
    lineas = _lineas(body)

    assert f"UID:{turno.id}{SUFIJO_UID}" in lineas
    assert _serializar(turno).count(f"UID:{turno.id}{SUFIJO_UID}") == 1
    assert "DTSTAMP:20261208T103000Z" in lineas
    assert "SUMMARY:clases\\, grupo" in lineas
    assert "DESCRIPTION:Grupo A\\, nivel 2" in lineas


def test_sin_descripcion_no_hay_linea_description():
    """R-ACC-98, #128 (seccion 4): DESCRIPTION solo se escribe si el turno tiene descripcion."""
    body = _serializar(_turno(description=None))

    assert not any(linea.startswith("DESCRIPTION:") for linea in _lineas(body))


def test_summary_usa_etiqueta_de_type_labels_escapada_y_conserva_description():
    """R-ACC-98, #375: SUMMARY usa la etiqueta legible de type_labels escapada y mantiene DESCRIPTION."""
    turno = _turno(type="dias_sueltos", description="Grupo B")
    body = _serializar(turno, type_labels={"dias_sueltos": "Dias sueltos, grupo; B"})
    lineas = _lineas(body)

    assert "SUMMARY:Dias sueltos\\, grupo\\; B" in lineas
    assert "SUMMARY:dias_sueltos" not in lineas
    assert "DESCRIPTION:Grupo B" in lineas


@pytest.mark.parametrize(
    "type_labels",
    [
        pytest.param(None, id="sin_mapa"),
        pytest.param({}, id="sin_definicion"),
        pytest.param({"dias_sueltos": ""}, id="etiqueta_vacia"),
        pytest.param({"dias_sueltos": "   "}, id="etiqueta_espacios"),
    ],
)
def test_summary_vuelve_al_codigo_si_falta_etiqueta_o_esta_vacia(type_labels):
    """R-ACC-98, #375: sin etiqueta valida en type_labels, SUMMARY usa el codigo del tipo."""
    body = _serializar(_turno(type="dias_sueltos"), type_labels=type_labels)

    assert "SUMMARY:dias_sueltos" in _lineas(body)


def test_summary_con_etiqueta_sin_descripcion_no_escribe_description():
    """R-ACC-98, #375: con etiqueta en SUMMARY y sin descripcion, no se escribe DESCRIPTION."""
    body = _serializar(_turno(type="dias_sueltos", description=None), type_labels={"dias_sueltos": "Dias sueltos"})
    lineas = _lineas(body)

    assert "SUMMARY:Dias sueltos" in lineas
    assert not any(linea.startswith("DESCRIPTION:") for linea in lineas)


def test_un_vevent_por_turno_y_calendario_vacio_sin_eventos():
    """R-ACC-98, #128 (seccion 4): cada turno produce un VEVENT; sin turnos solo cabecera y pie."""
    assert _serializar().count("BEGIN:VEVENT") == 0
    assert _serializar(_turno(), _turno()).count("BEGIN:VEVENT") == 2


def test_no_escribe_importes_duracion_extra_data_ni_snapshot():
    """R-ACC-98, R-TUR-32, #128 (seccion 4): net_amount, gross_amount, calculation_snapshot, duration y extra_data no salen."""
    turno = _turno(
        net_amount=Decimal("4242.17"),
        gross_amount=Decimal("5151.23"),
        duration=Decimal("3.7331"),
        extra_data={"nota": "EXTRA-9137-x"},
        calculation_snapshot={"marca": "SNAP-5566-y"},
    )
    body = _serializar(turno)

    for secreto in ("4242.17", "5151.23", "3.7331", "EXTRA-9137-x", "SNAP-5566-y"):
        assert secreto not in body


# ---------------------------------------------------------------- helpers de zona horaria (#465)


def _vtimezone(body: str) -> list[str]:
    lineas = _lineas(body)
    assert "BEGIN:VTIMEZONE" in lineas, "falta el bloque BEGIN:VTIMEZONE"
    inicio = lineas.index("BEGIN:VTIMEZONE")
    fin = lineas.index("END:VTIMEZONE")
    return lineas[inicio : fin + 1]


def _subcomponentes(bloque: list[str]) -> dict[str, dict[str, str]]:
    """Devuelve {'STANDARD': {propiedad: valor}, 'DAYLIGHT': {...}} de un VTIMEZONE."""
    subs: dict[str, dict[str, str]] = {}
    actual = None
    for linea in bloque:
        if linea in ("BEGIN:STANDARD", "BEGIN:DAYLIGHT"):
            actual = linea.removeprefix("BEGIN:")
            subs[actual] = {}
        elif linea in ("END:STANDARD", "END:DAYLIGHT"):
            actual = None
        elif actual is not None:
            clave, _, valor = linea.partition(":")
            subs[actual][clave] = valor
    return subs


def _offset(valor: str) -> timedelta:
    """Convierte '+0200' o '-0500' en timedelta."""
    coincidencia = _OFFSET_RE.match(valor)
    assert coincidencia, f"TZOFFSET mal formado: {valor}"
    signo = -1 if coincidencia.group(1) == "-" else 1
    return signo * timedelta(hours=int(coincidencia.group(2)), minutes=int(coincidencia.group(3)))


def _ultimo_domingo(anio: int, mes: int) -> date:
    dia = date(anio, mes, calendar.monthrange(anio, mes)[1])
    while dia.weekday() != 6:
        dia -= timedelta(days=1)
    return dia


def _transiciones(body: str, anio: int) -> list[tuple[datetime, timedelta, timedelta]]:
    """Transiciones del VTIMEZONE en un anio: (instante UTC naive, offset antes, offset despues), ordenadas.

    Solo interpreta la regla RRULE:FREQ=YEARLY;BYMONTH=m;BYDAY=-1SU que emite el serializador.
    """
    subs = _subcomponentes(_vtimezone(body))
    assert set(subs) == {"STANDARD", "DAYLIGHT"}, "el VTIMEZONE debe tener STANDARD y DAYLIGHT"
    resultado = []
    for sub in subs.values():
        antes = _offset(sub["TZOFFSETFROM"])
        despues = _offset(sub["TZOFFSETTO"])
        regla = dict(parte.split("=", 1) for parte in sub["RRULE"].split(";"))
        assert regla["FREQ"] == "YEARLY" and regla["BYDAY"] == "-1SU", sub["RRULE"]
        arranque = datetime.strptime(sub["DTSTART"], "%Y%m%dT%H%M%S").time()
        # DTSTART del VTIMEZONE va en hora local del offset anterior (TZOFFSETFROM)
        local = datetime.combine(_ultimo_domingo(anio, int(regla["BYMONTH"])), arranque)
        resultado.append((local - antes, antes, despues))
    return sorted(resultado)


def _instante_segun_vtimezone(body: str, local: datetime) -> datetime:
    """Instante UTC (aware) que el VTIMEZONE emitido asigna a una hora local, con fold=0 (RFC 5545 3.3.5).

    Regla: si la hora local cae antes del umbral de una transicion (max de los dos offsets sobre el
    instante UTC), se aplica el offset anterior a esa transicion. Cubre hueco y repeticion.
    """
    offset = None
    transiciones = _transiciones(body, local.year)
    for instante_utc, antes, despues in transiciones:
        if local < instante_utc + max(antes, despues):
            offset = antes
            break
    if offset is None:
        offset = transiciones[-1][2]
    return (local - offset).replace(tzinfo=UTC)


def _instante_segun_zoneinfo(local: datetime) -> datetime:
    """Referencia: zoneinfo con fold=0, que implementa la misma convencion que RFC 5545 3.3.5."""
    return local.replace(tzinfo=ZoneInfo(_ZONA), fold=0).astimezone(UTC)


def _hora_local(body: str, propiedad: str) -> datetime:
    """Hora local de la unica linea '<propiedad>;TZID=<zona>:...' del calendario."""
    prefijo = f"{propiedad};TZID={_ZONA}:"
    coincidencias = [linea for linea in _lineas(body) if linea.startswith(prefijo)]
    assert len(coincidencias) == 1, coincidencias
    return datetime.strptime(coincidencias[0].removeprefix(prefijo), "%Y%m%dT%H%M%S")


# ---------------------------------------------------------------- zona horaria del calendario (#465)


def test_calendario_declara_vtimezone_europe_madrid_con_reglas_cet_cest():
    """R-ACC-98, #465: VTIMEZONE con TZID y subcomponentes STANDARD (CET) y DAYLIGHT (CEST) con su RRULE."""
    body = _serializar(_turno())
    bloque = _vtimezone(body)

    assert f"TZID:{_ZONA}" in bloque
    assert _subcomponentes(bloque) == {
        "STANDARD": {
            "TZOFFSETFROM": "+0200",
            "TZOFFSETTO": "+0100",
            "TZNAME": "CET",
            "DTSTART": "19701025T030000",
            "RRULE": "FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
        },
        "DAYLIGHT": {
            "TZOFFSETFROM": "+0100",
            "TZOFFSETTO": "+0200",
            "TZNAME": "CEST",
            "DTSTART": "19700329T020000",
            "RRULE": "FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
        },
    }


def test_vtimezone_va_antes_del_primer_vevent():
    """R-ACC-98, #465: el bloque VTIMEZONE aparece antes del primer VEVENT."""
    lineas = _lineas(_serializar(_turno()))

    assert lineas.index("BEGIN:VTIMEZONE") < lineas.index("BEGIN:VEVENT")
    assert lineas.index("END:VTIMEZONE") < lineas.index("BEGIN:VEVENT")


def test_vtimezone_presente_en_calendario_vacio():
    """R-ACC-98, #465: un calendario sin turnos tambien lleva VTIMEZONE y X-WR-TIMEZONE."""
    body = _serializar()

    assert _serializar().count("BEGIN:VEVENT") == 0
    assert f"TZID:{_ZONA}" in _vtimezone(body)
    assert f"X-WR-TIMEZONE:{_ZONA}" in _lineas(body)


def test_cabecera_x_wr_timezone_va_justo_despues_de_x_wr_calname():
    """R-ACC-98, #465: X-WR-TIMEZONE aparece inmediatamente tras X-WR-CALNAME."""
    lineas = _lineas(_serializar(nombre="Turnos"))
    posicion = lineas.index("X-WR-CALNAME:Turnos")

    assert lineas[posicion + 1] == f"X-WR-TIMEZONE:{_ZONA}"


def test_zona_horaria_constante_coincide_con_cabecera_vtimezone_y_tzid():
    """R-ACC-98, #465: la constante publica es Europe/Madrid y es la que sale en cabecera, VTIMEZONE y TZID."""
    assert serializer.ZONA_HORARIA == _ZONA

    body = _serializar(_turno())

    assert f"X-WR-TIMEZONE:{serializer.ZONA_HORARIA}" in _lineas(body)
    assert f"TZID:{serializer.ZONA_HORARIA}" in _vtimezone(body)
    assert f"DTSTART;TZID={serializer.ZONA_HORARIA}:20261210T090000" in _lineas(body)


def test_la_zona_sale_solo_de_la_constante_monkeypatch(monkeypatch):
    """R-ACC-98, #465: cambiar ZONA_HORARIA cambia cabecera, VTIMEZONE y TZID; no queda Madrid en el calendario."""
    monkeypatch.setattr(serializer, "ZONA_HORARIA", "Europe/Paris")

    body = serialize_calendar(
        [_turno(start_time=time(9, 0), end_time=time(11, 0))],
        calendar_name="Turnos",
        now=AHORA,
    )

    assert "X-WR-TIMEZONE:Europe/Paris" in _lineas(body)
    assert "TZID:Europe/Paris" in _vtimezone(body)
    assert "DTSTART;TZID=Europe/Paris:20261210T090000" in _lineas(body)
    assert "Madrid" not in body


def test_literal_de_la_zona_solo_aparece_una_vez_en_el_serializador():
    """R-ACC-98, #465: el literal Europe/Madrid vive solo en la constante ZONA_HORARIA del serializador."""
    codigo = Path(serializer.__file__).read_text(encoding="utf-8")

    assert codigo.count("Europe/Madrid") == 1


# ---------------------------------------------------------------- hora absoluta (#465)


@pytest.mark.parametrize(
    ("fecha", "inicio", "fin", "utc_inicio", "utc_fin"),
    [
        pytest.param(
            date(2026, 12, 15),
            time(10, 0),
            time(12, 0),
            datetime(2026, 12, 15, 9, 0, tzinfo=UTC),
            datetime(2026, 12, 15, 11, 0, tzinfo=UTC),
            id="invierno_cet_plus_01",
        ),
        pytest.param(
            date(2026, 7, 15),
            time(10, 0),
            time(12, 0),
            datetime(2026, 7, 15, 8, 0, tzinfo=UTC),
            datetime(2026, 7, 15, 10, 0, tzinfo=UTC),
            id="verano_cest_plus_02",
        ),
        pytest.param(
            date(2026, 3, 29),
            time(10, 0),
            time(12, 0),
            datetime(2026, 3, 29, 8, 0, tzinfo=UTC),
            datetime(2026, 3, 29, 10, 0, tzinfo=UTC),
            id="cambio_marzo_tras_el_salto",
        ),
        pytest.param(
            date(2026, 10, 25),
            time(10, 0),
            time(12, 0),
            datetime(2026, 10, 25, 9, 0, tzinfo=UTC),
            datetime(2026, 10, 25, 11, 0, tzinfo=UTC),
            id="cambio_octubre_tras_el_retroceso",
        ),
        pytest.param(
            date(2026, 3, 29),
            time(2, 30),
            time(4, 0),
            datetime(2026, 3, 29, 1, 30, tzinfo=UTC),
            datetime(2026, 3, 29, 2, 0, tzinfo=UTC),
            id="hueco_marzo_0230_inexistente",
        ),
        pytest.param(
            date(2026, 10, 25),
            time(2, 30),
            time(3, 30),
            datetime(2026, 10, 25, 0, 30, tzinfo=UTC),
            datetime(2026, 10, 25, 2, 30, tzinfo=UTC),
            id="repeticion_octubre_0230_ambigua",
        ),
    ],
)
def test_hora_absoluta_del_vtimezone_coincide_con_zoneinfo(fecha, inicio, fin, utc_inicio, utc_fin):
    """R-ACC-98, #465: el instante UTC que implica TZID + VTIMEZONE es el correcto (no solo el texto).

    Hueco (RFC 5545 3.3.5): una hora inexistente se interpreta con el offset anterior al cambio.
    El 2026-03-29 02:30 no existe; con offset +01:00 vale 01:30Z (= 03:30 CEST).
    Repeticion (RFC 5545 3.3.5): una hora ambigua se interpreta con la primera ocurrencia, el offset
    anterior al cambio. El 2026-10-25 02:30 ocurre dos veces; con +02:00 (CEST) vale 00:30Z.
    En ambos casos coincide con zoneinfo fold=0.
    """
    body = _serializar(_turno(start_date=fecha, end_date=fecha, start_time=inicio, end_time=fin))

    local_inicio = _hora_local(body, "DTSTART")
    local_fin = _hora_local(body, "DTEND")

    assert _instante_segun_vtimezone(body, local_inicio) == utc_inicio
    assert _instante_segun_vtimezone(body, local_fin) == utc_fin
    assert _instante_segun_zoneinfo(local_inicio) == utc_inicio
    assert _instante_segun_zoneinfo(local_fin) == utc_fin


# ---------------------------------------------------------------- formato de fechas sin hora y limites (#465)


def test_turno_sin_hora_no_lleva_tzid_y_sigue_siendo_value_date():
    """R-ACC-98, #465: los turnos de dia completo siguen como VALUE=DATE, sin TZID ni hora."""
    body = _serializar(_turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 12), start_time=None, end_time=None))
    lineas = _lineas(body)
    evento = lineas[lineas.index("BEGIN:VEVENT") : lineas.index("END:VEVENT") + 1]

    assert "DTSTART;VALUE=DATE:20261210" in evento
    assert "DTEND;VALUE=DATE:20261213" in evento
    assert not any("TZID" in linea for linea in evento)


def test_ninguna_linea_supera_75_octetos_con_vtimezone_y_tzid():
    """R-ACC-98, #465: con VTIMEZONE, TZID y texto largo, ninguna linea fisica supera 75 octetos."""
    body = _serializar(_turno(description="Turno de " + "ñ" * 120 + " y " + "a" * 90))
    lineas = _lineas(body)

    assert any(linea.startswith("DTSTART;TZID=") for linea in lineas)
    for linea in lineas:
        if linea:
            assert len(linea.encode("utf-8")) <= 75, linea
