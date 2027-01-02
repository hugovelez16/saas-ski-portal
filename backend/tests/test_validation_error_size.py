"""Acotacion del tamano del 422 de validacion (#725).

El 422 de request_validation_error_handler no puede amplificar el cuerpo recibido: `input` y `ctx`
solo se conservan si su JSON ocupa como mucho 1024 caracteres y anida como mucho 20 niveles; `detail`
tiene como maximo 50 errores; `msg` y cada texto de `loc` se truncan a 500 caracteres. `type`, `loc`
y `msg` siempre estan presentes.
"""

import asyncio
import json
import secrets

import main
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

REGISTER_PATH = "/v2/auth/register"
MAX_DETAIL = 50
MAX_TEXTO = 500


def _marcador() -> str:
    """Marcador unico para detectar fugas del relleno en la respuesta."""
    return f"marca-{secrets.token_hex(8)}"


def _post_json(client: TestClient, cuerpo: str):
    return client.post(
        REGISTER_PATH,
        content=cuerpo.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )


def _ejecuta_manejador(errores: list[dict]) -> dict:
    """Llama al manejador directamente con errores sinteticos y devuelve el cuerpo JSON."""
    exc = RequestValidationError(errores)
    resp = asyncio.run(main.request_validation_error_handler(None, exc))
    assert resp.status_code == 422
    return json.loads(resp.body)


# R-VALIDACION-422 (#725): cuerpo de ~1 MB sin obligatorios -> 422 pequeno, sin input ni relleno.
def test_cuerpo_grande_responde_422_pequeno_sin_input(client: TestClient):
    marcador = _marcador()
    relleno = marcador + "a" * (1_000_000 - len(marcador))
    resp = _post_json(client, json.dumps({"relleno": relleno}))

    assert resp.status_code == 422, f"status inesperado: {resp.status_code}"
    assert len(resp.content) < 20_000, f"respuesta demasiado grande: {len(resp.content)} bytes"
    body = resp.json()
    assert body["detail"], "detail vacio"
    for err in body["detail"]:
        assert "input" not in err, "error con input de un cuerpo de 1 MB"
    assert marcador not in resp.text, "el relleno aparece en la respuesta"


# R-VALIDACION-422 (#725): valor de 100.000 caracteres que falla validacion -> sin input, respuesta pequena.
def test_campo_de_100000_caracteres_no_se_repite_en_el_422(client: TestClient):
    marcador = _marcador()
    valor = marcador + "x" * (100_000 - len(marcador))
    cuerpo = {
        "email": "persona@example.com",
        "password": secrets.token_urlsafe(16),
        "first_name": valor,
        "last_name": "Prueba",
    }
    resp = _post_json(client, json.dumps(cuerpo))

    assert resp.status_code == 422, f"status inesperado: {resp.status_code}"
    assert len(resp.content) < 20_000, f"respuesta demasiado grande: {len(resp.content)} bytes"
    body = resp.json()
    errores_nombre = [err for err in body["detail"] if "first_name" in err["loc"]]
    assert errores_nombre, "no hay error para first_name"
    for err in errores_nombre:
        assert "input" not in err, "el error de first_name conserva input de 100.000 caracteres"
    assert marcador not in resp.text, "el valor de 100.000 caracteres aparece en la respuesta"


# R-VALIDACION-422 (#725): como maximo 50 errores en detail, aunque haya 10.000 fallos.
def test_detail_se_limita_a_50_errores_con_manejador_directo():
    errores = [
        {"type": "missing", "loc": ("body", f"campo_{i}"), "msg": "Field required", "input": {}}
        for i in range(10_000)
    ]
    body = _ejecuta_manejador(errores)
    assert len(body["detail"]) == MAX_DETAIL, f"len(detail) = {len(body['detail'])}"


# R-VALIDACION-422 (#725): msg y texto de loc se truncan a 500 caracteres; ctx enorme se omite.
def test_msg_loc_y_ctx_enormes_se_acotan_con_manejador_directo():
    marcador = _marcador()
    errores = [
        {
            "type": "value_error",
            "loc": ("body", marcador + "l" * 100_000),
            "msg": marcador + "m" * 100_000,
            "input": "valor",
            "ctx": {"dato": "c" * 100_000},
        }
    ]
    body = _ejecuta_manejador(errores)
    err = body["detail"][0]
    assert len(err["msg"]) <= MAX_TEXTO, f"msg de {len(err['msg'])} caracteres"
    assert all(len(parte) <= MAX_TEXTO for parte in err["loc"] if isinstance(parte, str)), "texto de loc sin truncar"
    assert "ctx" not in err, "ctx enorme conservado"
    assert {"type", "loc", "msg"} <= err.keys(), "falta type, loc o msg"


# R-VALIDACION-422 (#725): ctx pequeno con un ValueError se conserva.
def test_ctx_pequeno_con_value_error_se_conserva_con_manejador_directo():
    errores = [
        {
            "type": "value_error",
            "loc": ("body", "campo"),
            "msg": "Valor no valido",
            "input": "x",
            "ctx": {"error": ValueError("motivo breve")},
        }
    ]
    body = _ejecuta_manejador(errores)
    assert "ctx" in body["detail"][0], "ctx pequeno omitido"


# R-VALIDACION-422 (#725): el tamano del 422 no crece con el tamano del cuerpo.
def test_tamano_de_respuesta_no_crece_con_el_cuerpo(client: TestClient):
    relleno_10kb = _post_json(client, json.dumps({"relleno": "a" * 10_000}))
    relleno_1mb = _post_json(client, json.dumps({"relleno": "a" * 1_000_000}))

    assert relleno_10kb.status_code == 422
    assert relleno_1mb.status_code == 422
    diferencia = abs(len(relleno_1mb.content) - len(relleno_10kb.content))
    assert diferencia < 1000, f"diferencia de {diferencia} bytes entre 10 KB y 1 MB"


# R-VALIDACION-422 (#725): input pequeno de un error missing se conserva.
def test_input_pequeno_se_conserva_en_error_missing(client: TestClient):
    cuerpo = {"email": "persona@example.com"}
    resp = _post_json(client, json.dumps(cuerpo))

    assert resp.status_code == 422, f"status inesperado: {resp.status_code}"
    errores_missing = [err for err in resp.json()["detail"] if err["type"] == "missing"]
    assert errores_missing, "no hay errores missing"
    for err in errores_missing:
        assert "input" in err, "input pequeno omitido"
        assert err["input"] == cuerpo
