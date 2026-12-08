"""Redaccion del token del feed iCal en logs (issue #128, seccion 6). Sin BD."""

import logging
import secrets

import log_redaction
from log_redaction import CalendarFeedTokenFilter, install_log_redaction, redact_calendar_feed_path

REDACTADO = "/v2/calendar-feed/[redacted]"


def test_redacta_el_token_de_la_ruta_del_feed():
    """R-ACC-100, R-ACC-98, #128 (seccion 6): /v2/calendar-feed/<token>.ics pasa a /v2/calendar-feed/[redacted]."""
    token = secrets.token_urlsafe(32)

    assert redact_calendar_feed_path(f"/v2/calendar-feed/{token}.ics") == REDACTADO


def test_redacta_con_prefijo_api():
    """R-ACC-100, #128 (seccion 6): la redaccion funciona tambien con el prefijo /api del gateway."""
    token = secrets.token_urlsafe(32)

    assert redact_calendar_feed_path(f"/api/v2/calendar-feed/{token}.ics") == f"/api{REDACTADO}"


def test_redacta_con_query_string_sin_dejar_el_token():
    """R-ACC-100, #128 (seccion 6): con query string el token tampoco queda en el resultado."""
    token = secrets.token_urlsafe(32)

    resultado = redact_calendar_feed_path(f"/v2/calendar-feed/{token}.ics?x=1")

    assert token not in resultado
    assert REDACTADO in resultado


def test_otras_rutas_quedan_intactas():
    """R-ACC-100, #128 (seccion 6): rutas que no son del feed no se tocan."""
    for ruta in ("/v2/me/calendar-feed", "/v2/work-logs", "/api/v2/push/test", "/v2/calendar-feed"):
        assert redact_calendar_feed_path(ruta) == ruta


def test_filtro_reescribe_la_ruta_de_uvicorn_access_y_no_descarta_el_registro():
    """R-ACC-100, #128 (seccion 6): el filtro quita el token de args[2] y devuelve True."""
    token = secrets.token_urlsafe(32)
    args = ("127.0.0.1:1", "GET", f"/v2/calendar-feed/{token}.ics", "1.1", 200)
    registro = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d', args, None)

    assert CalendarFeedTokenFilter().filter(registro) is True
    assert token not in registro.getMessage()
    assert registro.args[2] == REDACTADO
    assert registro.args[0] == "127.0.0.1:1"
    assert registro.args[4] == 200


def test_filtro_no_falla_con_registros_sin_ruta_de_feed():
    """R-ACC-100, #128 (seccion 6): registros sin ruta del feed pasan sin cambios."""
    registro = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, "arranque", (), None)

    assert CalendarFeedTokenFilter().filter(registro) is True
    assert registro.getMessage() == "arranque"


def test_install_log_redaction_anade_el_filtro_una_sola_vez():
    """R-ACC-100, #128 (seccion 6): install_log_redaction es idempotente sobre el logger uvicorn.access."""
    logger = logging.getLogger("uvicorn.access")
    # main.py ya lo instala al importarse (conftest importa main): da igual el estado previo,
    # tras varias llamadas debe quedar exactamente un filtro.
    install_log_redaction()
    install_log_redaction()

    filtros = [f for f in logger.filters if isinstance(f, CalendarFeedTokenFilter)]
    assert len(filtros) == 1


def test_el_modulo_expone_las_funciones_del_contrato():
    """R-ACC-100, #128 (seccion 6): API publica del modulo log_redaction."""
    assert callable(log_redaction.redact_calendar_feed_path)
    assert callable(log_redaction.install_log_redaction)
    assert issubclass(log_redaction.CalendarFeedTokenFilter, logging.Filter)
