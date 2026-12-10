"""La aplicacion solo expone rutas v2 y /health; los modulos crud y schemas estan retirados (#235, O4).

Se recorre `main.app.routes`: cada `APIRoute` debe ser `/v2/...` o `/health`. Las rutas de documentacion de
FastAPI (openapi, docs, redoc) no son `APIRoute` y se excluyen explicitamente.
"""

import importlib.util

import main
from fastapi.routing import APIRoute

ALLOWED_NON_V2_API_PATHS = frozenset({"/health"})
FASTAPI_DOCS_PATHS = frozenset({"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"})


def _api_route_paths() -> list[str]:
    paths = []
    for route in main.app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in FASTAPI_DOCS_PATHS:
            continue
        paths.append(route.path)
    return paths


# O4 (docs/preguntas-abiertas.md) y #235: no queda ninguna ruta v1 en la aplicacion.
def test_every_api_route_is_v2_or_health():
    offending = sorted(
        path
        for path in _api_route_paths()
        if not path.startswith("/v2/") and path not in ALLOWED_NON_V2_API_PATHS
    )

    assert offending == [], f"rutas fuera de /v2/ o /health: {offending}"


# #235: los modulos top-level crud.py y schemas.py se borran; su contenido pasa a src/ y routers/v2/.
def test_crud_and_schemas_top_level_modules_are_removed():
    assert importlib.util.find_spec("crud") is None
    assert importlib.util.find_spec("schemas") is None
