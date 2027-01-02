"""Limite de espera de bloqueos en PostgreSQL (#664).

Contrato:
- database.LOCK_TIMEOUT_MS = 5000 y database.apply_lock_timeout(engine): solo en PostgreSQL registra un
  evento "connect" que ejecuta SET lock_timeout y confirma (commit) la conexion DBAPI, para que el valor
  sobreviva al rollback del pool. En otros dialectos no hace nada.
- main.py aplica el limite al motor de la aplicacion y responde 503 (con Retry-After: 5 y X-Request-ID)
  cuando PostgreSQL devuelve 55P03 (lock_not_available). Cualquier otro OperationalError sigue en 500.

Los tests sin PostgreSQL usan SQLite o una ruta temporal. Los marcados `postgres` necesitan
TEST_DATABASE_URL y se saltan sin esa variable. Nunca usan DATABASE_URL.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import database
import main
import models
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from tests.factories import make_company, make_member, make_token, make_user, make_work_log

REQUEST_ID_HEADER = "X-Request-ID"
MSG_BUSY = "El recurso esta ocupado, intentalo de nuevo en unos segundos"
MSG_INTERNAL = "Internal Server Error"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
MIN_WAIT_SECONDS = 4
MAX_WAIT_SECONDS = 15
JOIN_TIMEOUT_SECONDS = 30
RATES = {"particular": {"base_rate": 20}}
SIN_PGCODE = object()


class _DriverError(Exception):
    """Imita la excepcion del driver (psycopg2) con el atributo pgcode."""

    def __init__(self, pgcode=None):
        super().__init__("error simulado del driver")
        if pgcode is not SIN_PGCODE:
            self.pgcode = pgcode


# Caso -> pgcode que lleva la excepcion del driver (SIN_PGCODE: el atributo no existe).
CASOS_OPERATIONAL_ERROR = {
    "lock-not-available": ("55P03", 503),
    "query-canceled": ("57014", 500),
    "sin-pgcode": (SIN_PGCODE, 500),
}


@pytest.fixture
def temp_routes():
    """Registra una ruta de prueba en main.app que lanza OperationalError y la retira al terminar."""
    router = APIRouter()
    added = []

    async def _boom(case: str):
        pgcode, _ = CASOS_OPERATIONAL_ERROR[case]
        raise OperationalError("SELECT 1", {}, _DriverError(pgcode))

    router.add_api_route("/_test/lock-timeout/{case}", _boom, methods=["GET"])
    route = router.routes[-1]
    added.append(route)
    main.app.router.routes.append(route)
    yield
    for item in added:
        if item in main.app.router.routes:
            main.app.router.routes.remove(item)


@pytest.fixture
def raw_client():
    return TestClient(main.app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# 1. Sin PostgreSQL: manejador del OperationalError 55P03
# ---------------------------------------------------------------------------


def test_lock_not_available_responde_503_con_cabeceras(temp_routes, raw_client):
    # #664: 55P03 (lock_not_available) se traduce a 503 con Retry-After y request_id
    resp = raw_client.get(
        "/_test/lock-timeout/lock-not-available", headers={REQUEST_ID_HEADER: "req-abc_12345678"}
    )

    assert resp.status_code == 503, resp.text
    assert resp.json() == {"detail": MSG_BUSY, "request_id": "req-abc_12345678"}
    assert resp.headers["Retry-After"] == "5"
    assert resp.headers[REQUEST_ID_HEADER] == "req-abc_12345678"


def test_lock_not_available_sin_cabecera_de_entrada_genera_request_id(temp_routes, raw_client):
    # #664 y #59: sin X-Request-ID de entrada, el 503 lleva un id generado y coincide con la cabecera
    resp = raw_client.get("/_test/lock-timeout/lock-not-available")

    assert resp.status_code == 503, resp.text
    assert resp.headers["Retry-After"] == "5"
    assert resp.headers[REQUEST_ID_HEADER]
    assert resp.json()["request_id"] == resp.headers[REQUEST_ID_HEADER]


@pytest.mark.parametrize("case", ["query-canceled", "sin-pgcode"])
def test_otro_operational_error_sigue_en_500(temp_routes, raw_client, case):
    # #664: cualquier OperationalError que no sea 55P03 conserva el 500 generico del manejador global
    resp = raw_client.get(f"/_test/lock-timeout/{case}", headers={REQUEST_ID_HEADER: "req-abc_12345678"})

    assert resp.status_code == 500, resp.text
    assert resp.json()["detail"] == MSG_INTERNAL
    assert resp.json()["request_id"] == resp.headers[REQUEST_ID_HEADER]
    assert "Retry-After" not in resp.headers


# ---------------------------------------------------------------------------
# 2. Sin PostgreSQL: apply_lock_timeout no hace nada fuera de PostgreSQL
# ---------------------------------------------------------------------------


def test_apply_lock_timeout_en_sqlite_no_registra_nada():
    # #664: en SQLite no se registra ningun evento "connect" y las consultas siguen funcionando
    engine = create_engine("sqlite://")
    try:
        antes = list(engine.pool.dispatch.connect)

        database.apply_lock_timeout(engine)

        assert list(engine.pool.dispatch.connect) == antes
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar() == 1
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. PostgreSQL real: el valor se fija y sobrevive al pool
# ---------------------------------------------------------------------------


@pytest.mark.postgres
def test_lock_timeout_de_5s_sobrevive_al_pool():
    # #664: el SET se confirma en el evento connect; el rollback al devolver al pool no lo deshace
    engine = create_engine(TEST_DATABASE_URL)
    try:
        database.apply_lock_timeout(engine)

        with engine.connect() as conn:
            assert conn.execute(text("SHOW lock_timeout")).scalar() == "5s"
            conn.rollback()
            assert conn.execute(text("SHOW lock_timeout")).scalar() == "5s"

        # Se vuelve a pedir la conexion al pool tras devolverla (reset con rollback)
        with engine.connect() as conn:
            assert conn.execute(text("SHOW lock_timeout")).scalar() == "5s"
    finally:
        engine.dispose()


@pytest.mark.postgres
def test_motor_sin_aplicar_conserva_el_valor_por_defecto_de_postgres():
    # #664: fuera de apply_lock_timeout (scripts y migraciones) no hay limite de espera
    engine = create_engine(TEST_DATABASE_URL)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SHOW lock_timeout")).scalar() == "0"
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 4. PostgreSQL real: peticion HTTP bloqueada por una fila con FOR UPDATE
# ---------------------------------------------------------------------------


@pytest.fixture
def lock_timeout_engine():
    if not TEST_DATABASE_URL:
        pytest.skip("requiere PostgreSQL: define TEST_DATABASE_URL")
    engine = create_engine(TEST_DATABASE_URL)
    database.apply_lock_timeout(engine)
    yield engine
    engine.dispose()


def _commit_fixture(engine):
    """Empresa, usuario con membresia y un turno del propio usuario, confirmados para otras sesiones."""
    # #669: un unico commit, ningun otro worker ve el usuario sin membresia
    with engine.connect() as connection, connection.begin():
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            company = make_company(session)
            user = make_user(session)
            make_member(session, user, company, rates_config=RATES)
            log = make_work_log(session, user, company, extra_data={})
            # El token se genera dentro de la sesion: tras el commit los atributos estan expirados
            token = make_token(user, company)
            return str(company.id), str(user.id), str(log.id), token


def _drop_fixture(engine, company_id: str, user_id: str) -> None:
    with Session(engine) as session:
        session.query(models.WorkLog).filter(models.WorkLog.company_id == company_id).delete()
        session.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).delete()
        session.query(models.User).filter(models.User.id == user_id).delete()
        session.query(models.Company).filter(models.Company.id == company_id).delete()
        session.commit()


@pytest.mark.postgres
def test_peticion_con_fila_bloqueada_responde_503_en_unos_segundos(lock_timeout_engine):
    # #664: la edicion espera al FOR UPDATE de otra sesion como mucho 5 s y responde 503 (no cuelga)
    company_id, user_id, log_id, token = _commit_fixture(lock_timeout_engine)
    blocker = Session(lock_timeout_engine)
    resultado: dict = {}

    def _override_get_db():
        session = Session(lock_timeout_engine)
        try:
            yield session
        finally:
            session.close()

    def _peticion():
        client = TestClient(main.app, raise_server_exceptions=False)
        client.cookies.set("access_token", token)
        inicio = time.monotonic()
        resultado["resp"] = client.put(f"/v2/work-logs/{log_id}", json={"description": "bloqueada"})
        resultado["segundos"] = time.monotonic() - inicio

    main.app.dependency_overrides[database.get_db] = _override_get_db
    hilo = threading.Thread(target=_peticion, daemon=True)
    try:
        # Otra sesion retiene la fila con FOR UPDATE mientras dura la peticion
        blocker.execute(
            select(models.WorkLog).where(models.WorkLog.id == log_id).with_for_update()
        ).scalar_one()
        hilo.start()
        hilo.join(timeout=JOIN_TIMEOUT_SECONDS)

        assert not hilo.is_alive(), "la peticion no termino: el bloqueo no tiene limite de espera"
        resp = resultado["resp"]
        assert resp.status_code == 503, resp.text
        assert MIN_WAIT_SECONDS <= resultado["segundos"] <= MAX_WAIT_SECONDS
        assert resp.headers["Retry-After"] == "5"
        assert resp.json()["detail"] == MSG_BUSY
        assert resp.json()["request_id"] == resp.headers[REQUEST_ID_HEADER]
    finally:
        blocker.rollback()
        blocker.close()
        hilo.join(timeout=JOIN_TIMEOUT_SECONDS)
        main.app.dependency_overrides.pop(database.get_db, None)
        _drop_fixture(lock_timeout_engine, company_id, user_id)


# ---------------------------------------------------------------------------
# 5. Cableado: main.py aplica el limite al motor de la aplicacion
# ---------------------------------------------------------------------------

_SCRIPT_CABLEADO = """
import main
import database
nombres = [getattr(fn, "__name__", "") for fn in database.engine.pool.dispatch.connect]
print("LISTENERS=" + ",".join(nombres))
"""


def test_main_aplica_lock_timeout_al_motor_de_la_aplicacion():
    # #664: main.py llama a apply_lock_timeout(database.engine); sin esa llamada no hay listener connect
    # Sin conexiones: la URL apunta a un puerto cerrado y el motor solo se crea, no se conecta.
    backend_dir = Path(__file__).resolve().parents[1]
    entorno = os.environ.copy()
    entorno["DATABASE_URL"] = "postgresql://u@127.0.0.1:1/wiring_test"

    proceso = subprocess.run(
        [sys.executable, "-c", _SCRIPT_CABLEADO],
        cwd=backend_dir,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert proceso.returncode == 0, proceso.stderr
    lineas = [linea for linea in proceso.stdout.splitlines() if linea.startswith("LISTENERS=")]
    assert lineas, proceso.stdout
    nombres = lineas[-1].removeprefix("LISTENERS=").split(",")
    assert "_set_lock_timeout" in nombres, f"main.py no aplica apply_lock_timeout(database.engine): {nombres}"


@pytest.mark.postgres
def test_commit_fixture_confirma_en_una_sola_transaccion(lock_timeout_engine):
    # #669: _commit_fixture confirma todo el fixture en una unica transaccion (un solo commit)
    commits: list[int] = []

    def _contar_commit(_connection):
        commits.append(1)

    event.listen(lock_timeout_engine, "commit", _contar_commit)
    company_id = user_id = None
    try:
        company_id, user_id, _, _ = _commit_fixture(lock_timeout_engine)
        assert len(commits) == 1, f"commits de _commit_fixture: {len(commits)}"
    finally:
        event.remove(lock_timeout_engine, "commit", _contar_commit)
        if company_id is not None:
            _drop_fixture(lock_timeout_engine, company_id, user_id)
