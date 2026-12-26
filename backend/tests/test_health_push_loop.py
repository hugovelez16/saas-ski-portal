"""Latido del bucle de avisos push expuesto en /health (issue #472).

El bucle `push_notifications_loop` registra un latido tras cada ciclo completado. `/health` informa de si el
latido es reciente (<= PUSH_HEARTBEAT_MAX_AGE_SECONDS) sin cambiar el codigo de respuesta. El latido
solo indica que el bucle sigue vivo, no que los avisos se enviaran sin errores.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import main
import pytest
from src.push.domain.notification_policy import PUSH_HEARTBEAT_MAX_AGE_SECONDS
from src.push.infrastructure.background_tasks_queue import (
    push_loop_status,
    record_push_loop_heartbeat,
    reset_push_loop_heartbeat,
)

NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _latido_reseteado():
    """Cada test parte sin latido registrado y deja el estado limpio al terminar."""
    reset_push_loop_heartbeat()
    yield
    reset_push_loop_heartbeat()


class _Corte(Exception):
    """Lanzada por el sleep falso para cortar el bucle infinito tras un ciclo."""


def _cortar_tras_un_ciclo(monkeypatch):
    async def _sleep_falso(_seconds):
        raise _Corte()

    monkeypatch.setattr(asyncio, "sleep", _sleep_falso)


# Limite de antiguedad del latido definido en la politica de dominio (issue #472)
def test_limite_del_latido_es_300_segundos():
    assert PUSH_HEARTBEAT_MAX_AGE_SECONDS == 300


# Bucle vivo: latido reciente, /health lo reporta como a tiempo
def test_health_con_latido_reciente_marca_on_time(client):
    record_push_loop_heartbeat(now=datetime.now(UTC))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["push_loop"]["on_time"] is True
    assert body["push_loop"]["last_heartbeat"] is not None


# Latido atrasado: pasados mas de 300 s, on_time False pero /health sigue en 200 y status "ok"
def test_health_con_latido_atrasado_marca_no_on_time_y_responde_200(client):
    record_push_loop_heartbeat(now=datetime.now(UTC) - timedelta(seconds=PUSH_HEARTBEAT_MAX_AGE_SECONDS + 1))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["push_loop"]["on_time"] is False


# Sin bucle arrancado (p. ej. ENVIRONMENT=test o arranque sin lifespan): sin latido, 200 igualmente
def test_health_sin_bucle_arrancado_no_registra_latido(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["push_loop"] == {"last_heartbeat": None, "on_time": False}


# Limite exacto: 300 s de antiguedad siguen siendo a tiempo (comparacion <=)
def test_limite_exacto_de_300_segundos_sigue_on_time():
    record_push_loop_heartbeat(now=NOW)

    status = push_loop_status(now=NOW + timedelta(seconds=PUSH_HEARTBEAT_MAX_AGE_SECONDS))

    assert status["on_time"] is True


# Un segundo mas que el limite ya no es a tiempo
def test_un_segundo_mas_del_limite_no_es_on_time():
    record_push_loop_heartbeat(now=NOW)

    status = push_loop_status(now=NOW + timedelta(seconds=PUSH_HEARTBEAT_MAX_AGE_SECONDS + 1))

    assert status["on_time"] is False


# Formato: last_heartbeat es ISO 8601 con zona horaria UTC y refleja el instante registrado
def test_last_heartbeat_es_iso_8601_utc():
    record_push_loop_heartbeat(now=NOW)

    status = push_loop_status(now=NOW)

    parsed = datetime.fromisoformat(status["last_heartbeat"])
    assert parsed == NOW
    assert parsed.utcoffset() == timedelta(0)


# Sin latido, push_loop_status devuelve last_heartbeat None y on_time False
def test_push_loop_status_sin_latido():
    assert push_loop_status(now=NOW) == {"last_heartbeat": None, "on_time": False}


# Reset: tras reset_push_loop_heartbeat vuelve al estado sin latido
def test_reset_borra_el_latido():
    record_push_loop_heartbeat(now=NOW)

    reset_push_loop_heartbeat()

    assert push_loop_status(now=NOW) == {"last_heartbeat": None, "on_time": False}


# Tras un ciclo completado de push_notifications_loop se registra latido
def test_bucle_registra_latido_tras_ciclo_correcto(monkeypatch):
    async def _ciclo_ok():
        return None

    monkeypatch.setattr(main, "process_pending_notifications_job", _ciclo_ok)
    _cortar_tras_un_ciclo(monkeypatch)

    with pytest.raises(_Corte):
        asyncio.run(main.push_notifications_loop())

    assert push_loop_status()["last_heartbeat"] is not None


# Si el ciclo lanza excepcion no se registra latido (el bucle sigue vivo, pero el latido queda atrasado)
def test_bucle_no_registra_latido_si_el_ciclo_lanza(monkeypatch):
    async def _ciclo_roto():
        raise RuntimeError("fallo simulado del ciclo de avisos")

    monkeypatch.setattr(main, "process_pending_notifications_job", _ciclo_roto)
    _cortar_tras_un_ciclo(monkeypatch)

    with pytest.raises(_Corte):
        asyncio.run(main.push_notifications_loop())

    assert push_loop_status()["last_heartbeat"] is None
