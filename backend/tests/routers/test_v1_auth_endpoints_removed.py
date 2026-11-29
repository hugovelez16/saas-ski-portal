"""Retirada de los endpoints de autenticacion de la API v1 (#198).

Las rutas de login, 2FA, refresh, logout, sesiones y restablecimiento de contrasena pasan a `/v2/auth/...`.
`switch-scope`, `stop-impersonation` e `impersonate` siguen en v1 hasta #199.
"""

import re
import uuid

import main
import pytest

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
ABSENT_STATUS = (404, 405)

RETIRED_OPERATIONS = [
    ("GET", "/auth/dev-status"),
    ("POST", "/auth/dev-login"),
    ("POST", "/token"),
    ("POST", "/verify-2fa"),
    ("POST", "/refresh-token"),
    ("POST", "/logout"),
    ("POST", "/2fa/setup"),
    ("POST", "/2fa/activate"),
    ("POST", "/2fa/disable"),
    ("GET", "/sessions"),
    ("DELETE", "/sessions/{}"),
    ("POST", "/auth/forgot-password"),
    ("POST", "/auth/reset-password"),
]

KEPT_FOR_199 = [
    ("POST", "/auth/switch-scope"),
    ("POST", "/admin/stop-impersonation"),
    ("POST", "/admin/impersonate/{}"),
]


def _normalize(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]*\}", lambda _match: str(uuid.uuid4()), path)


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
def test_retired_auth_operation_is_absent_from_openapi(method, path):
    assert (method, _normalize(path)) not in _openapi_operations()


@pytest.mark.parametrize("method, path", RETIRED_OPERATIONS, ids=[_op_id(op) for op in RETIRED_OPERATIONS])
def test_retired_auth_operation_answers_404_or_405(client, method, path):
    resp = client.request(method, _concrete(path))

    assert resp.status_code in ABSENT_STATUS, f"{method} {path}: {resp.status_code} {resp.text}"


@pytest.mark.parametrize("method, path", KEPT_FOR_199, ids=[_op_id(op) for op in KEPT_FOR_199])
def test_scope_and_impersonation_remain_until_199(method, path):
    assert (method, _normalize(path)) in _openapi_operations()
