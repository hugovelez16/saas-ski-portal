"""Errores de validacion con bytes no UTF-8 en el cuerpo (#659).

Un cuerpo con bytes crudos que no son UTF-8 (p. ej. b"\\xff") no puede decodificarse.
El manejador de RequestValidationError incluye `input` en el 422, y ese valor no debe
contener los bytes crudos ni provocar un 500 (UnicodeDecodeError). El `input` de un
error de cuerpo no decodificable se sustituye por el marcador "<N bytes>".
"""

import json
import secrets

from fastapi.testclient import TestClient

REGISTER_PATH = "/v2/auth/register"
RAW_BYTES = b"\xff"
BYTES_MARKER = "<1 bytes>"


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _email() -> str:
    return f"nuevo_{secrets.token_hex(4)}@vesotel.com"


def _valid_payload(**overrides) -> dict:
    payload = {
        "email": _email(),
        "password": _pw(),
        "first_name": "Laura",
        "last_name": "Gomez",
    }
    payload.update(overrides)
    return payload


def test_cuerpo_no_utf8_responde_422_con_detalle(client: TestClient):
    """#659: bytes no UTF-8 en el cuerpo -> 422 con detail de lista, no 500."""
    # #659: un cuerpo no decodificable es un error de validacion del cliente (422), no un 500.
    resp = client.post(
        REGISTER_PATH,
        content=RAW_BYTES,
        headers={"Content-Type": "text/plain"},
    )

    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert isinstance(body["detail"], list) and body["detail"], body
    for err in body["detail"]:
        assert "loc" in err and "type" in err and "msg" in err, err


def test_input_de_error_no_contiene_bytes_crudos(client: TestClient):
    """#659: en el 422 por bytes no UTF-8, `input` vale el marcador, no los bytes crudos."""
    # #659: el `input` nunca reenvia bytes crudos; se sustituye por "<N bytes>".
    resp = client.post(
        REGISTER_PATH,
        content=RAW_BYTES,
        headers={"Content-Type": "text/plain"},
    )

    assert resp.status_code == 422, resp.text
    body = resp.json()
    inputs = [err["input"] for err in body["detail"] if "input" in err]
    assert inputs, body
    assert any(value == BYTES_MARKER for value in inputs), body
    assert all(value == BYTES_MARKER for value in inputs), body
    assert "\\xff" not in resp.text


def test_422_de_texto_utf8_conserva_input(client: TestClient):
    """#659: un cuerpo de texto UTF-8 que no es JSON sigue devolviendo su texto como `input`."""
    resp = client.post(
        REGISTER_PATH,
        content=b"hola",
        headers={"Content-Type": "text/plain"},
    )

    assert resp.status_code == 422, resp.text
    assert [err["input"] for err in resp.json()["detail"]] == ["hola"]


def test_422_de_json_valido_conserva_input_del_cuerpo(client: TestClient):
    """#659: un 422 de JSON valido (falta last_name) sigue devolviendo el dict enviado como `input`."""
    # #659: el cambio no altera los errores de cuerpo JSON decodificable.
    payload = _valid_payload()
    del payload["last_name"]

    resp = client.post(
        REGISTER_PATH,
        content=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 422, resp.text
    body = resp.json()
    missing = [
        err for err in body["detail"] if err["type"] == "missing" and "last_name" in err["loc"]
    ]
    assert missing, body
    assert all(err["input"] == payload for err in missing), body
