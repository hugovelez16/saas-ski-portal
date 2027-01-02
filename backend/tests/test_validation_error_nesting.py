"""JSON muy anidado en errores de validacion (#723).

Un cuerpo con listas o diccionarios de profundidad 2000 provoca RecursionError en
request_validation_error_handler al serializar el `input` del 422, y el cliente recibe un 500.
El 422 esperado no incluye `input` ni `ctx`, y el valor anidado no aparece ni en la respuesta
ni en los logs. El cuerpo se construye como texto (json.dumps tambien recursaria).
"""

import logging
import secrets

import pytest
from fastapi.testclient import TestClient

REGISTER_PATH = "/v2/auth/register"
DEPTH = 2000


def _marcador() -> str:
    """Marcador unico para la hoja mas profunda, usado para detectar fugas en respuesta y logs."""
    return f"marca-{secrets.token_hex(8)}"


def _anidado(kind: str, marcador: str) -> str:
    """Devuelve una lista o un diccionario de profundidad DEPTH cuya hoja contiene el marcador."""
    if kind == "lista":
        return "[" * DEPTH + f'"{marcador}"' + "]" * DEPTH
    return '{"a":' * DEPTH + f'"{marcador}"' + "}" * DEPTH


def _cuerpo(ubicacion: str, anidado: str) -> str:
    """Coloca el anidado como cuerpo completo o como valor del campo `email`."""
    if ubicacion == "cuerpo":
        return anidado
    return '{"email": ' + anidado + "}"


@pytest.mark.parametrize("kind", ["lista", "diccionario"])
@pytest.mark.parametrize("ubicacion", ["cuerpo", "campo"])
def test_json_anidado_responde_422_con_detalle_sin_input(client: TestClient, kind: str, ubicacion: str):
    """#723: JSON de profundidad 2000 -> 422 con detail de lista sin `input` ni `ctx`, no 500."""
    # #723: un RecursionError al serializar el error daria 500; el 422 debe ser un error de cliente.
    cuerpo = _cuerpo(ubicacion, _anidado(kind, _marcador()))

    resp = client.post(
        REGISTER_PATH,
        content=cuerpo.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 422, f"status inesperado: {resp.status_code}"
    body = resp.json()
    assert isinstance(body["detail"], list) and body["detail"], "detail vacio o no es lista"
    for err in body["detail"]:
        assert {"type", "loc", "msg"} <= err.keys(), "error sin type, loc o msg"
        assert "input" not in err and "ctx" not in err, "error con input o ctx"


@pytest.mark.parametrize("kind", ["lista", "diccionario"])
@pytest.mark.parametrize("ubicacion", ["cuerpo", "campo"])
def test_valor_anidado_no_aparece_en_respuesta_ni_en_logs(
    client: TestClient, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str], kind: str, ubicacion: str
):
    """#723: el marcador de la hoja no aparece en resp.text, en los logs ni en la salida estandar."""
    # #723: el valor anidado no se reenvia en el 422 ni se registra al fallar la validacion.
    caplog.set_level(logging.DEBUG)
    marcador = _marcador()
    cuerpo = _cuerpo(ubicacion, _anidado(kind, marcador))

    resp = client.post(
        REGISTER_PATH,
        content=cuerpo.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 422, f"status inesperado: {resp.status_code}"
    salida = capsys.readouterr()
    assert marcador not in resp.text, "el valor anidado aparece en la respuesta"
    assert marcador not in caplog.text, "el valor anidado aparece en los logs"
    assert marcador not in salida.out and marcador not in salida.err, "el valor anidado aparece en stdout o stderr"
