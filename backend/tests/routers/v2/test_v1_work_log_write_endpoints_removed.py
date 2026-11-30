"""
Retirada de las escrituras de turnos de la API v1 (#231).

Alta, alta masiva, edicion, borrado y vista previa de recalculo pasan a /v2/work-logs. En v1 esas rutas
no existen: el esquema OpenAPI no contiene la operacion y una peticion real responde 404 o 405.
Las lecturas de v1 (GET /work-logs) se mantienen y se comprueban en positivo.
"""

import re
import uuid

import main
import pytest

from tests.factories import as_user, make_company, make_member, make_user

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

# Plantillas de ruta sin nombres de parametro: "{}" sustituye a cualquier {param}.
RETIRED_OPERATIONS = [
    ("POST", "/work-logs"),
    ("POST", "/work-logs/bulk"),
    ("PUT", "/work-logs/{}"),
    ("DELETE", "/work-logs/{}"),
    ("POST", "/work-logs/{}/recalculate-preview"),
]

KEPT_OPERATIONS = [
    ("GET", "/work-logs"),
]


def _normalize(path: str) -> str:
    """Sustituye el nombre de cada parametro de ruta por '{}' para comparar plantillas."""
    return re.sub(r"\{[^}]+\}", "{}", path)


def _concrete(path: str) -> str:
    """Rellena cada parametro con un UUID para que la peticion llegue a la ruta si esta existe."""
    return re.sub(r"\{[^}]+\}", lambda _match: str(uuid.uuid4()), path)


def _v1_operations() -> set[tuple[str, str]]:
    schema = main.app.openapi()
    return {
        (method.upper(), _normalize(path))
        for path, operations in schema["paths"].items()
        for method in operations
        if method in HTTP_METHODS
    }


def _op_id(op: tuple[str, str]) -> str:
    method, path = op
    return f"{method} {path}"


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_write_operation_is_absent_from_v1_openapi(method, path):
    # #231: las escrituras de turnos se sirven solo desde /v2/work-logs
    assert (method, _normalize(path)) not in _v1_operations()


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_write_operation_answers_404_or_405(client, method, path):
    # #231: una peticion a la ruta retirada de v1 no llega a ningun handler
    resp = client.request(method, _concrete(path), json={})

    assert resp.status_code in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"


@pytest.mark.parametrize("method, path", KEPT_OPERATIONS, ids=[_op_id(op) for op in KEPT_OPERATIONS])
def test_kept_read_operation_is_still_in_v1_openapi(method, path):
    # #231: las lecturas de turnos siguen en v1
    assert (method, _normalize(path)) in _v1_operations()


@pytest.mark.parametrize("method, path", KEPT_OPERATIONS, ids=[_op_id(op) for op in KEPT_OPERATIONS])
def test_kept_read_operation_still_routes(client, method, path):
    # #231: la lectura de turnos sigue enrutada (la respuesta no es 404/405)
    resp = client.request(method, _concrete(path))

    assert resp.status_code not in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"


def test_authenticated_worker_can_still_list_work_logs(db, client):
    # #231: un usuario autenticado de la empresa sigue pudiendo listar sus turnos en v1
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company)
    as_user(client, user, company)

    resp = client.get("/work-logs")

    assert resp.status_code == 200, resp.text
