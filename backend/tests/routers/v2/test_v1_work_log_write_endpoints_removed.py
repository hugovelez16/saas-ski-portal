"""
Retirada de los endpoints de turnos de la API v1 (#231 escrituras, #232 lecturas).

Alta, alta masiva, edicion, borrado y vista previa de recalculo pasan a /v2/work-logs (#231). Listado, resumen,
informes y facturacion pasan a /v2/work-logs, /v2/work-logs/summary, /v2/work-logs/reports y
/v2/work-logs/billing-summary (#232). En v1 esas rutas no existen: el esquema OpenAPI no contiene la operacion
y una peticion real responde 404 o 405.
"""

import re
import uuid

import main
import pytest

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

# Plantillas de ruta sin nombres de parametro: "{}" sustituye a cualquier {param}.
RETIRED_OPERATIONS = [
    ("POST", "/work-logs"),
    ("POST", "/work-logs/bulk"),
    ("PUT", "/work-logs/{}"),
    ("DELETE", "/work-logs/{}"),
    ("POST", "/work-logs/{}/recalculate-preview"),
    ("GET", "/work-logs"),
    ("GET", "/work-logs/summary"),
    ("GET", "/work-logs/reports"),
    ("GET", "/work-logs/billing-summary"),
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
def test_retired_work_log_operation_is_absent_from_v1_openapi(method, path):
    # #231 y #232: las escrituras y lecturas de turnos se sirven solo desde /v2/work-logs
    assert (method, _normalize(path)) not in _v1_operations()


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_work_log_operation_answers_404_or_405(client, method, path):
    # #231 y #232: una peticion a la ruta retirada de v1 no llega a ningun handler
    resp = client.request(method, _concrete(path), json={})

    assert resp.status_code in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"
