"""
Retirada de la consulta y purga de auditoria de la API v1 (#234).

Los endpoints /audit-logs (listado, catalogo de acciones, vista previa y purga) se migran a la API v2
(/v2/admin/audit-logs). Se comprueba en dos niveles: el esquema OpenAPI de la aplicacion no contiene la
operacion y una peticion real responde 404 o 405. Las operaciones v2 se comprueban en positivo.
"""

import re
import uuid

import main
import pytest

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

# Plantillas de ruta sin nombres de parametro: "{}" sustituye a cualquier {param}.
RETIRED_OPERATIONS = [
    ("GET", "/audit-logs"),
    ("GET", "/audit-logs/actions"),
    ("GET", "/audit-logs/purge-preview"),
    ("POST", "/audit-logs/purge"),
]

MIGRATED_OPERATIONS = [
    ("GET", "/v2/admin/audit-logs"),
    ("GET", "/v2/admin/audit-logs/actions"),
    ("GET", "/v2/admin/audit-logs/purge-preview"),
    ("POST", "/v2/admin/audit-logs/purge"),
]


def _normalize(path: str) -> str:
    """Sustituye el nombre de cada parametro de ruta por '{}' para comparar plantillas."""
    return re.sub(r"\{[^}]+\}", "{}", path)


def _concrete(path: str) -> str:
    """Rellena cada parametro con un UUID para que la peticion llegue a la ruta si esta existe."""
    return re.sub(r"\{[^}]+\}", lambda _match: str(uuid.uuid4()), path)


def _openapi_operations() -> set[tuple[str, str]]:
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
def test_retired_audit_operation_is_absent_from_openapi(method, path):
    # #234: la operacion v1 de auditoria ya no forma parte del esquema
    assert (method, _normalize(path)) not in _openapi_operations()


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_audit_operation_answers_404_or_405(client, method, path):
    # #234: una peticion a la ruta v1 retirada responde 404 o 405
    resp = client.request(method, _concrete(path))

    assert resp.status_code in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"


@pytest.mark.parametrize("method, path", MIGRATED_OPERATIONS, ids=[_op_id(op) for op in MIGRATED_OPERATIONS])
def test_migrated_audit_operation_is_in_openapi(method, path):
    # #234: la operacion equivalente existe en la API v2 (/v2/admin/audit-logs)
    assert (method, _normalize(path)) in _openapi_operations()
