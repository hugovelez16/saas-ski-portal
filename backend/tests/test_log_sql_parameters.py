"""Parametros SQL fuera de los logs en las rutas de error de main.py (#732).

Un OperationalError de SQLAlchemy incluye en su texto el bloque "[parameters: ...]" con los valores
enlazados. Las rutas de main.py que registran ese error (limpieza de sesiones, bucle de avisos push,
middleware log_requests y manejador 500) no deben volcar esos valores en stdout ni en el logger.

El motor es una copia del modulo database.py (misma configuracion que produccion) apuntando a un
SQLite temporal sin tablas: cualquier consulta con parametros lanza un OperationalError real.
Los valores sentinela se generan en cada ejecucion. Ningun test usa DATABASE_URL del entorno.
"""

import asyncio
import importlib.util
import logging
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import main
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

RUTA_DATABASE = Path(__file__).resolve().parents[1] / "database.py"
RUTA_TEMPORAL = "/_test/log-sql/parametros"
SQL_CON_PARAMETROS = text("SELECT * FROM missing_table WHERE token = :token")
MARCADOR_PARAMETROS = "[parameters:"
DIAS_SESIONES = 30


@pytest.fixture
def motor_copia(tmp_path, monkeypatch):
    """Motor real de database.py cargado como modulo aparte, sobre un SQLite temporal sin tablas."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/x.db")
    spec = importlib.util.spec_from_file_location("database_copy", RUTA_DATABASE)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    yield modulo.engine
    modulo.engine.dispose()


@pytest.fixture
def ruta_sql_fallida(motor_copia):
    """Registra en main.app una ruta que ejecuta una consulta con parametros fallida y la retira al terminar.

    Devuelve el valor sentinela que viaja como parametro de la consulta.
    """
    token = secrets.token_urlsafe(32)
    router = APIRouter()

    def _consulta_fallida():
        with motor_copia.connect() as conn:
            conn.execute(SQL_CON_PARAMETROS, {"token": token})

    router.add_api_route(RUTA_TEMPORAL, _consulta_fallida, methods=["GET"])
    route = router.routes[-1]
    main.app.router.routes.append(route)
    try:
        yield token
    finally:
        if route in main.app.router.routes:
            main.app.router.routes.remove(route)


def _assert_sin_parametros(texto: str, token: str) -> None:
    """Comprueba que el texto no contiene el valor sentinela ni el bloque de parametros de SQLAlchemy."""
    assert token not in texto
    assert MARCADOR_PARAMETROS not in texto


def test_limpieza_de_sesiones_no_registra_la_fecha_limite(motor_copia, monkeypatch, capsys):
    # #732: el OperationalError de la limpieza de sesiones no vuelca la fecha limite (parametro) en stdout
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(bind=motor_copia))
    fechas_limite = {(datetime.now(UTC) - timedelta(days=DIAS_SESIONES)).date()}

    main.perform_session_cleanup()

    fechas_limite.add((datetime.now(UTC) - timedelta(days=DIAS_SESIONES)).date())
    salida = capsys.readouterr().out
    assert "Session Cleanup Error:" in salida, "el error no se registro: la prueba no comprueba nada"
    assert MARCADOR_PARAMETROS not in salida
    for fecha in fechas_limite:
        assert f"{fecha:%Y-%m-%d}" not in salida
        assert f"{fecha.year}, {fecha.month}, {fecha.day}" not in salida


def test_bucle_de_avisos_push_no_registra_los_parametros(motor_copia, monkeypatch, capsys):
    # #732: el bucle de avisos push imprime el error sin los parametros de la consulta fallida
    token = secrets.token_urlsafe(32)

    async def _job_fallido():
        with motor_copia.connect() as conn:
            conn.execute(SQL_CON_PARAMETROS, {"token": token})

    async def _sleep_cancela(_segundos):
        raise asyncio.CancelledError()

    monkeypatch.setattr(main, "process_pending_notifications_job", _job_fallido)
    monkeypatch.setattr(main.asyncio, "sleep", _sleep_cancela)

    # El primer sleep cancela el bucle tras el ciclo fallido; asyncio.run propaga la cancelacion
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.push_notifications_loop())

    salida = capsys.readouterr().out
    assert "Error en bucle de avisos push:" in salida, "el error no se registro: la prueba no comprueba nada"
    _assert_sin_parametros(salida, token)


def test_middleware_log_requests_no_registra_los_parametros(ruta_sql_fallida, capsys):
    # #732: el middleware log_requests registra "Request Failed" sin volcar los parametros del OperationalError
    cliente = TestClient(main.app, raise_server_exceptions=False)

    resp = cliente.get(RUTA_TEMPORAL)

    assert resp.status_code == 500, resp.text
    assert ruta_sql_fallida not in resp.text
    salida = capsys.readouterr().out
    assert "Request Failed:" in salida, "el error no se registro: la prueba no comprueba nada"
    _assert_sin_parametros(salida, ruta_sql_fallida)


def test_manejador_500_no_registra_los_parametros_en_el_log(ruta_sql_fallida, caplog):
    # #732: el logger.error del manejador 500 (con exc_info) no incluye los parametros en el texto del log
    cliente = TestClient(main.app, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR):
        resp = cliente.get(RUTA_TEMPORAL)

    assert resp.status_code == 500, resp.text
    assert "Error no controlado" in caplog.text, "el error no se registro: la prueba no comprueba nada"
    _assert_sin_parametros(caplog.text, ruta_sql_fallida)
