"""Valores de fila fuera de los logs en los errores del driver de PostgreSQL (#739, CLAUDE.md regla 9).

hide_parameters=True (#732) quita el bloque "[parameters: ...]", pero el mensaje de psycopg2 sigue
llevando valores: DETAIL de las violaciones de restriccion ("Key (col)=(valor)", "Failing row
contains (...)"), el fragmento "LINE 1:" y el literal de "invalid input syntax". Ni stdout ni el
logger (incluido el traceback de exc_info) deben contenerlos; si deben conservar el tipo del error,
el request_id y el nombre de la restriccion.

El motor es una copia del modulo database.py (misma configuracion que produccion) apuntando a
TEST_DATABASE_URL, sobre una tabla propia de nombre unico que se borra al terminar. Los valores se
generan en cada ejecucion. Ningun test usa DATABASE_URL del entorno.
"""

import importlib.util
import logging
import os
import secrets
import traceback
from pathlib import Path

import main
import psycopg2
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, Text, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base

pytestmark = pytest.mark.postgres

RUTA_DATABASE = Path(__file__).resolve().parents[1] / "database.py"
RUTA_TEMPORAL = "/_test/log-db-error/valores"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
REQUEST_ID_HEADER = "X-Request-ID"


@pytest.fixture
def tabla():
    """Tabla propia con UNIQUE con nombre, NOT NULL y CHECK; se borra al terminar."""
    nombre = f"t739_{secrets.token_hex(8)}"
    admin = create_engine(TEST_DATABASE_URL)
    with admin.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE {nombre} ("
                "id serial PRIMARY KEY, "
                "email text, "
                "name text NOT NULL, "
                "amount integer, "
                f"CONSTRAINT uq_{nombre}_email UNIQUE (email), "
                f"CONSTRAINT ck_{nombre}_amount CHECK (amount > 0))"
            )
        )
    try:
        yield nombre
    finally:
        with admin.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {nombre}"))
        admin.dispose()


@pytest.fixture
def motor_copia(tabla, monkeypatch):
    """Motor real de database.py cargado como modulo aparte, sobre TEST_DATABASE_URL.

    Depende de `tabla` para que sus conexiones se cierren antes del DROP TABLE.
    """
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    spec = importlib.util.spec_from_file_location("database_copy_739", RUTA_DATABASE)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    yield modulo.engine
    modulo.engine.dispose()


@pytest.fixture
def registrar_ruta():
    """Registra en main.app una ruta temporal que ejecuta la operacion dada y la retira al terminar."""
    rutas = []

    def _registrar(operacion):
        router = APIRouter()
        router.add_api_route(RUTA_TEMPORAL, operacion, methods=["GET"])
        route = router.routes[-1]
        main.app.router.routes.append(route)
        rutas.append(route)

    yield _registrar

    for route in rutas:
        if route in main.app.router.routes:
            main.app.router.routes.remove(route)


def _assert_sin_valores(texto: str, valores: list[str]) -> None:
    """Comprueba que el texto no contiene los valores ni los fragmentos del driver que los transportan."""
    for valor in valores:
        assert valor not in texto, "un valor de la fila o de la consulta aparece en el registro"
    assert "DETAIL" not in texto
    assert "LINE " not in texto


def _pedir_y_comprobar(capsys, caplog, valores: list[str], tipos: tuple[str, ...], restriccion: str | None = None):
    """Lanza la peticion a la ruta temporal y comprueba stdout (log_requests) y log (manejador 500)."""
    request_id = f"req-{secrets.token_hex(8)}"
    cliente = TestClient(main.app, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR):
        resp = cliente.get(RUTA_TEMPORAL, headers={REQUEST_ID_HEADER: request_id})

    assert resp.status_code == 500, resp.text
    for valor in valores:
        assert valor not in resp.text
    capturado = capsys.readouterr()
    assert "Request Failed:" in capturado.out, "el error no se registro: la prueba no comprueba nada"
    assert "Error no controlado" in caplog.text, "el error no se registro: la prueba no comprueba nada"

    for texto in (capturado.out + capturado.err, caplog.text):
        _assert_sin_valores(texto, valores)
        assert request_id in texto
        assert any(tipo in texto for tipo in tipos), f"falta el tipo de la excepcion: {tipos}"
        if restriccion:
            assert restriccion in texto


def test_violacion_de_unicidad_no_registra_la_clave_duplicada(
    tabla, motor_copia, registrar_ruta, capsys, caplog
):
    # #739: el DETAIL "Key (email)=(valor) already exists" no llega a stdout ni al log
    email = secrets.token_urlsafe(16)
    nombre = secrets.token_urlsafe(16)
    sql = text(f"INSERT INTO {tabla} (email, name) VALUES (:email, :name)")
    with motor_copia.begin() as conn:
        conn.execute(sql, {"email": email, "name": nombre})

    def _duplicar():
        with motor_copia.begin() as conn:
            conn.execute(sql, {"email": email, "name": nombre})

    registrar_ruta(_duplicar)

    _pedir_y_comprobar(
        capsys, caplog, [email, nombre], ("IntegrityError", "UniqueViolation"), restriccion=f"uq_{tabla}_email"
    )


@pytest.mark.parametrize(
    ("con_nombre", "amount", "tipo_driver"),
    [(False, 1, "NotNullViolation"), (True, -1, "CheckViolation")],
    ids=["not-null", "check"],
)
def test_violacion_not_null_o_check_no_registra_la_fila(
    tabla, motor_copia, registrar_ruta, capsys, caplog, con_nombre, amount, tipo_driver
):
    # #739: el DETAIL "Failing row contains (...)" no llega a stdout ni al log
    email = secrets.token_urlsafe(16)
    nombre = secrets.token_urlsafe(16) if con_nombre else None

    def _insertar_fila_invalida():
        with motor_copia.begin() as conn:
            conn.execute(
                text(f"INSERT INTO {tabla} (email, name, amount) VALUES (:email, :name, :amount)"),
                {"email": email, "name": nombre, "amount": amount},
            )

    registrar_ruta(_insertar_fila_invalida)

    valores = [valor for valor in (email, nombre) if valor]
    _pedir_y_comprobar(capsys, caplog, valores, ("IntegrityError", tipo_driver))


@pytest.mark.parametrize("tipo_sql", ["integer", "uuid"])
def test_data_error_no_registra_el_valor_no_valido(motor_copia, registrar_ruta, capsys, caplog, tipo_sql):
    # #739: ni "invalid input syntax ... "valor"" ni el fragmento "LINE 1:" llegan a stdout ni al log
    valor = secrets.token_urlsafe(16)

    def _convertir():
        with motor_copia.connect() as conn:
            conn.execute(text(f"SELECT CAST(:valor AS {tipo_sql})"), {"valor": valor})

    registrar_ruta(_convertir)

    _pedir_y_comprobar(capsys, caplog, [valor], ("DataError", "InvalidTextRepresentation"))


def test_traceback_de_la_excepcion_propagada_no_contiene_valores(motor_copia, registrar_ruta):
    # #739: lo que registraria uvicorn (traceback completo, con la causa de psycopg2) tampoco lleva el valor
    valor = secrets.token_urlsafe(16)

    def _convertir():
        with motor_copia.connect() as conn:
            conn.execute(text("SELECT CAST(:valor AS uuid)"), {"valor": valor})

    registrar_ruta(_convertir)
    cliente = TestClient(main.app)

    with pytest.raises(Exception) as excinfo:
        cliente.get(RUTA_TEMPORAL)

    traza = "".join(traceback.format_exception(excinfo.value))
    assert "InvalidTextRepresentation" in traza or "DataError" in traza
    _assert_sin_valores(traza, [valor])


def test_commit_orm_con_logger_exception_conserva_orig_y_pgcode(tabla, motor_copia, caplog):
    # #739: Session.commit + logger.exception no registra la clave; exc.orig conserva clase y pgcode
    class Fila(declarative_base()):
        __tablename__ = tabla
        id = Column(Integer, primary_key=True)
        email = Column(Text)
        name = Column(Text, nullable=False)

    email = secrets.token_urlsafe(16)
    nombre = secrets.token_urlsafe(16)
    with Session(motor_copia) as session:
        session.add(Fila(email=email, name=nombre))
        session.commit()

    with caplog.at_level(logging.ERROR), Session(motor_copia) as session:
        session.add(Fila(email=email, name=nombre))
        try:
            session.commit()
        except IntegrityError as exc:
            logging.getLogger(__name__).exception("fallo al guardar")
            error = exc
        else:
            pytest.fail("el commit duplicado no fallo")

    assert isinstance(error.orig, psycopg2.errors.UniqueViolation)
    assert error.orig.pgcode == "23505"
    assert "fallo al guardar" in caplog.text
    assert "UniqueViolation" in caplog.text
    assert f"uq_{tabla}_email" in caplog.text
    _assert_sin_valores(caplog.text, [email, nombre])
    _assert_sin_valores(str(error), [email, nombre])
