"""Serializador iCalendar del feed de turnos (issue #128, seccion 4). Funcion pura, sin BD."""

import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal

import pytest
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.services.icalendar_serializer import escape_text, fold_line, serialize_calendar

AHORA = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)
SUFIJO_UID = "@saas-ski-portal"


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
    """R-ACC-98, #128 (seccion 4): cabecera fija con X-WR-CALNAME escapado y pie END:VCALENDAR."""
    body = _serializar(nombre="Turnos, Ana; test")
    lineas = _lineas(body)

    assert lineas[0] == "BEGIN:VCALENDAR"
    assert "VERSION:2.0" in lineas
    assert "PRODID:-//saas-ski-portal//calendar-feed//ES" in lineas
    assert "CALSCALE:GREGORIAN" in lineas
    assert "METHOD:PUBLISH" in lineas
    assert "X-WR-CALNAME:Turnos\\, Ana\\; test" in lineas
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


def test_turno_con_hora_usa_dtstart_y_dtend_flotantes():
    """R-ACC-98, #128 (seccion 4): con hora, DTSTART y DTEND son hora flotante (sin Z ni TZID)."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 10), start_time=time(9, 0), end_time=time(13, 30))
    )
    lineas = _lineas(body)

    assert "DTSTART:20261210T090000" in lineas
    assert "DTEND:20261210T133000" in lineas
    assert not any(linea.startswith("DTSTART") and "VALUE=DATE" in linea for linea in lineas)


def test_turno_que_cruza_medianoche_usa_la_fecha_de_fin():
    """R-ACC-98, #128 (seccion 4): DTEND usa end_date + end_time."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 11), start_time=time(22, 0), end_time=time(2, 0))
    )

    assert "DTSTART:20261210T220000" in _lineas(body)
    assert "DTEND:20261211T020000" in _lineas(body)


def test_turno_sin_hora_usa_value_date_y_dtend_al_dia_siguiente():
    """R-ACC-98, #128 (seccion 4): sin hora, VALUE=DATE y DTEND = end_date + 1 dia."""
    body = _serializar(
        _turno(start_date=date(2026, 12, 10), end_date=date(2026, 12, 12), start_time=None, end_time=None)
    )
    lineas = _lineas(body)

    assert "DTSTART;VALUE=DATE:20261210" in lineas
    assert "DTEND;VALUE=DATE:20261213" in lineas


def test_turno_con_hora_de_inicio_sin_hora_de_fin_no_tiene_dtend():
    """R-ACC-98, #128 (seccion 4): sin end_time no se escribe DTEND."""
    body = _serializar(_turno(start_time=time(9, 0), end_time=None))
    lineas = _lineas(body)

    assert "DTSTART:20261210T090000" in lineas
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
