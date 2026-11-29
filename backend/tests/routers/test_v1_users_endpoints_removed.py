"""
Retirada de los endpoints de usuarios de la API v1 (#197).

Los endpoints `/users`, `/users/me`, `/users/{id}` y sus acciones se eliminan de v1; su sustituto es la
API v2 (`/v2/me`, `/v2/users/{id}`, `/v2/admin/users...`). `/users/{id}/sessions` sigue en v1 y no se prueba.
"""

import re
import uuid

import main
import pytest

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

RETIRED_OPERATIONS = [
    ("GET", "/users"),
    ("POST", "/users"),
    ("GET", "/users/me"),
    ("PUT", "/users/me"),
    ("POST", "/users/me/change-password"),
    ("GET", "/users/{}"),
    ("PUT", "/users/{}"),
    ("PUT", "/users/{}/status"),
    ("POST", "/users/{}/reset-password-email"),
    ("POST", "/users/{}/reset-2fa"),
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
