"""Retirada completa de los endpoints de autenticacion de la API v1 (#198 y #199).

Las rutas de login, 2FA, refresh, logout, sesiones, restablecimiento de contrasena,
cambio de empresa y salida de suplantacion pasan a `/v2/auth/...`; la suplantacion
pasa a `/v2/admin/impersonate/{user_id}`.
"""

import re
import uuid
from pathlib import Path

import main
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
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


def test_v1_auth_and_users_router_files_removed():
    assert not (BACKEND_DIR / "routers" / "auth.py").exists()
    assert not (BACKEND_DIR / "routers" / "users.py").exists()
