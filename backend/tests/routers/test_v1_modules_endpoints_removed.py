"""
Retirada de los endpoints de modulos de la API v1 (#229).

Los endpoints `/modules`, `/modules/me`, `/modules/subscriptions`, `/modules/{id}` y sus acciones se eliminan de v1;
su sustituto es la API v2 (`/v2/modules`, `/v2/modules/me`, `/v2/modules/subscriptions` y `/v2/admin/modules...`).
"""

import re
import uuid

import main
import pytest

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

RETIRED_OPERATIONS = [
    ("GET", "/modules"),
    ("POST", "/modules"),
    ("GET", "/modules/me"),
    ("GET", "/modules/subscriptions"),
    ("POST", "/modules/subscriptions"),
    ("PUT", "/modules/subscriptions/{}"),
    ("GET", "/modules/{}"),
    ("PUT", "/modules/{}"),
]


def _normalize(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]*\}", lambda _match: str(uuid.uuid4()), path)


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
def test_retired_operation_is_absent_from_v1_openapi(method, path):
    assert (method, _normalize(path)) not in _v1_operations()


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_operation_answers_404_or_405(client, method, path):
    resp = client.request(method, _concrete(path))

    assert resp.status_code in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"
