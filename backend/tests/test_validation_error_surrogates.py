"""Errores de validacion con surrogates Unicode sueltos en el cuerpo JSON (#639).

Un escape JSON como "\\ud800" es un surrogate suelto: Python lo acepta en str, pero no se puede
codificar a UTF-8. El manejador de RequestValidationError incluye `input` en el 422, y al
serializarlo no debe producirse un 500. El cuerpo se envia como bytes crudos porque el cliente
HTTP no puede codificar el surrogate.
"""

import json
import secrets

from fastapi.testclient import TestClient

REGISTER_PATH = "/v2/auth/register"
SURROGATE = "\ud800"
REPLACEMENT = "\ufffd"


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _email() -> str:
    return f"nuevo_{secrets.token_hex(4)}@vesotel.com"


def _raw_json_body(payload: dict) -> bytes:
    # json.dumps con ensure_ascii (por defecto) escapa el surrogate como \ud800 en texto ASCII.
    return json.dumps(payload).encode("ascii")


def _post_raw(client: TestClient, payload: dict):
    return client.post(
        REGISTER_PATH,
        content=_raw_json_body(payload),
        headers={"Content-Type": "application/json"},
    )


def _locs(resp) -> list[tuple]:
    return [tuple(err["loc"]) for err in resp.json()["detail"]]


def _valid_payload(**overrides) -> dict:
    payload = {
        "email": _email(),
        "password": _pw(),
        "first_name": "Laura",
        "last_name": "Gomez",
    }
    payload.update(overrides)
    return payload


def test_first_name_con_surrogate_responde_422_con_detalle(client):
    """#639: surrogate suelto en first_name -> 422 JSON valido, no 500."""
    resp = _post_raw(client, _valid_payload(first_name=f"An{SURROGATE}a"))

    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert isinstance(body["detail"], list) and body["detail"]
    assert any("first_name" in loc for loc in _locs(resp)), body
    # El surrogate no puede viajar tal cual: en `input` queda sustituido por U+FFFD.
    first_name_errors = [err for err in body["detail"] if "first_name" in err["loc"]]
    assert all(SURROGATE not in json.dumps(err.get("input", "")) for err in first_name_errors)
    assert any(REPLACEMENT in str(err.get("input", "")) for err in first_name_errors), body


def test_last_name_con_surrogate_responde_422_con_detalle(client):
    """#639: surrogate suelto en last_name -> 422 JSON valido, no 500."""
    resp = _post_raw(client, _valid_payload(last_name=f"Go{SURROGATE}mez"))

    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert isinstance(body["detail"], list) and body["detail"]
    assert any("last_name" in loc for loc in _locs(resp)), body
    last_name_errors = [err for err in body["detail"] if "last_name" in err["loc"]]
    assert all(SURROGATE not in json.dumps(err.get("input", "")) for err in last_name_errors)
    assert any(REPLACEMENT in str(err.get("input", "")) for err in last_name_errors), body


def test_clave_con_surrogate_en_cuerpo_con_campo_obligatorio_ausente_responde_422(client):
    """#639: error 'missing' devuelve el cuerpo entero como input; una clave con surrogate no debe dar 500."""
    payload = _valid_payload()
    del payload["last_name"]
    payload[f"clave{SURROGATE}"] = "valor"

    resp = _post_raw(client, payload)

    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert any(err["type"] == "missing" and "last_name" in err["loc"] for err in body["detail"]), body
    assert SURROGATE not in resp.text


def test_surrogate_anidado_en_lista_y_dict_del_input_responde_422(client):
    """#639: surrogate dentro de listas y diccionarios anidados del input -> 422, no 500."""
    payload = _valid_payload()
    del payload["last_name"]
    payload["extra"] = {"items": [f"uno{SURROGATE}", {"nested": [f"dos{SURROGATE}"]}]}

    resp = _post_raw(client, payload)

    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert any(err["type"] == "missing" and "last_name" in err["loc"] for err in body["detail"]), body
    assert SURROGATE not in resp.text
