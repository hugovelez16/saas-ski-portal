"""Correlacion de peticiones con X-Request-ID (issue #59).

Toda respuesta lleva la cabecera X-Request-ID. Un id entrante valido (uuid4 o cadena alfanumerica
de 8 a 64 caracteres) se conserva; uno invalido o ausente se sustituye por un uuid4 nuevo. Los errores
500 y los errores de dominio con status >= 500 incluyen `request_id` en el cuerpo.

Las rutas temporales se registran en `main.app` solo durante cada test y se retiran al acabar.
"""

import uuid

import main
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel
from src.shared.domain.domain_exceptions import ServiceUnavailableException

REQUEST_ID_HEADER = "X-Request-ID"
VALID_ID = "req-abc_12345678"


class _Body(BaseModel):
    n: int


@pytest.fixture
def temp_routes():
    """Permite registrar rutas de prueba en la aplicacion real y las retira al terminar."""
    router = APIRouter()
    added = []

    def _add(method, path, endpoint):
        router.add_api_route(path, endpoint, methods=[method])
        route = router.routes[-1]
        added.append(route)
        main.app.router.routes.append(route)
        return route

    yield _add
    for route in added:
        if route in main.app.router.routes:
            main.app.router.routes.remove(route)


@pytest.fixture
def raw_client():
    return TestClient(main.app, raise_server_exceptions=False)


def _is_uuid4(value: str) -> bool:
    try:
        return uuid.UUID(value).version == 4
    except (ValueError, AttributeError, TypeError):
        return False


def test_health_200_lleva_request_id(raw_client):
    """Issue #59: toda respuesta incluye X-Request-ID (caso 200)."""
    resp = raw_client.get("/health")

    assert resp.status_code == 200, resp.text
    assert resp.headers.get(REQUEST_ID_HEADER)


def test_ruta_inexistente_404_lleva_request_id(raw_client):
    """Issue #59: toda respuesta incluye X-Request-ID (caso 404)."""
    resp = raw_client.get(f"/no-existe-{uuid.uuid4().hex}")

    assert resp.status_code == 404, resp.text
    assert resp.headers.get(REQUEST_ID_HEADER)


def test_validacion_422_lleva_request_id(raw_client, temp_routes):
    """Issue #59: toda respuesta incluye X-Request-ID (caso 422)."""

    async def _endpoint(body: _Body):
        return {"n": body.n}

    temp_routes("POST", "/_test_request_id/validar", _endpoint)

    resp = raw_client.post("/_test_request_id/validar", json={"n": "no-es-entero"})

    assert resp.status_code == 422, resp.text
    assert resp.headers.get(REQUEST_ID_HEADER)


def test_uuid4_valido_entrante_se_conserva(raw_client):
    """Issue #59: un id entrante valido (uuid4) se reutiliza tal cual."""
    incoming = str(uuid.uuid4())

    resp = raw_client.get("/health", headers={REQUEST_ID_HEADER: incoming})

    assert resp.status_code == 200, resp.text
    assert resp.headers.get(REQUEST_ID_HEADER) == incoming


def test_id_alfanumerico_valido_entrante_se_conserva(raw_client):
    """Issue #59: cadenas [A-Za-z0-9_-] de 8 a 64 caracteres se conservan."""
    resp = raw_client.get("/health", headers={REQUEST_ID_HEADER: VALID_ID})

    assert resp.status_code == 200, resp.text
    assert resp.headers.get(REQUEST_ID_HEADER) == VALID_ID


@pytest.mark.parametrize(
    "invalid_id",
    [
        "id con espacios",  # caracteres no permitidos
        "abc123",  # demasiado corto (6 caracteres)
        "a" * 100,  # demasiado largo
    ],
    ids=["con-espacios", "corto", "largo-100"],
)
def test_id_invalido_entrante_se_sustituye_por_uuid4(raw_client, invalid_id):
    """Issue #59: un id entrante invalido se descarta y se genera un uuid4 nuevo."""
    resp = raw_client.get("/health", headers={REQUEST_ID_HEADER: invalid_id})

    assert resp.status_code == 200, resp.text
    generated = resp.headers.get(REQUEST_ID_HEADER)
    assert generated != invalid_id
    assert _is_uuid4(generated), generated


def test_sin_cabecera_se_genera_uuid4(raw_client):
    """Issue #59: sin cabecera entrante se genera un uuid4."""
    resp = raw_client.get("/health")

    assert resp.status_code == 200, resp.text
    assert _is_uuid4(resp.headers.get(REQUEST_ID_HEADER))


def test_ruta_que_lanza_runtimeerror_devuelve_500_con_request_id_en_cuerpo(raw_client, temp_routes):
    """Issue #59: el 500 generico devuelve detail fijo y request_id igual a la cabecera."""

    async def _boom():
        raise RuntimeError("fallo interno de prueba")

    temp_routes("GET", "/_test_request_id/boom", _boom)

    resp = raw_client.get("/_test_request_id/boom", headers={REQUEST_ID_HEADER: VALID_ID})

    assert resp.status_code == 500, resp.text
    body = resp.json()
    assert body == {"detail": "Internal Server Error", "request_id": VALID_ID}
    assert resp.headers.get(REQUEST_ID_HEADER) == VALID_ID


def test_error_de_dominio_503_incluye_request_id_en_cuerpo(raw_client, temp_routes):
    """Issue #59: los errores de dominio con status >= 500 incluyen request_id en el cuerpo."""

    async def _unavailable():
        raise ServiceUnavailableException("Servicio no disponible de prueba")

    temp_routes("GET", "/_test_request_id/unavailable", _unavailable)

    resp = raw_client.get("/_test_request_id/unavailable", headers={REQUEST_ID_HEADER: VALID_ID})

    assert resp.status_code == 503, resp.text
    body = resp.json()
    assert body.get("request_id") == VALID_ID
    assert resp.headers.get(REQUEST_ID_HEADER) == VALID_ID
