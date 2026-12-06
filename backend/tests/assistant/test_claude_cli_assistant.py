"""Adaptador ClaudeCliAssistant (#251) probado con un ejecutable falso generado en tmp_path.

Reglas: ADR-0013 (CLI sin herramientas, sin sesion, entorno minimo, pregunta por stdin, sin secretos en logs).
El ejecutable falso es un script Python con shebang al interprete del test; registra argv, cwd, entorno
y stdin en un JSON y luego escribe la respuesta indicada en stdout.
"""

import json
import logging
import os
import secrets
import sys
import time
from pathlib import Path

import pytest
from src.assistant.domain.assistant import AssistantRole, AssistantUnavailableException, ConversationTurn
from src.assistant.domain.prompt import build_system_prompt, build_user_prompt
from src.assistant.infrastructure.claude_cli_assistant import ClaudeCliAssistant

MENSAJE_NO_DISPONIBLE = "El asistente no esta disponible en este momento"
HISTORIAL = [ConversationTurn(role="user", content="hola"), ConversationTurn(role="assistant", content="buenas")]
DOCS = ["Documento de prueba"]
ARGV_ESPERADO = [
    "-p",
    "--output-format",
    "text",
    "--tools",
    "",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--no-session-persistence",
    "--setting-sources",
    "",
    "--system-prompt",
]

SCRIPT_FALSO = """#!__PYTHON__
import json
import os
import sys
import time

with open(__REGISTRO__, "w", encoding="utf-8") as f:
    json.dump(
        {
            "argv": sys.argv[1:],
            "cwd": os.getcwd(),
            "cwd_contenido": sorted(os.listdir(os.getcwd())),
            "env": dict(os.environ),
            "stdin": sys.stdin.buffer.read().decode("utf-8"),
        },
        f,
    )
time.sleep(__DUERME__)
sys.stderr.write(__STDERR__)
sys.stdout.buffer.write(__SALIDA__.encode("utf-8"))
sys.exit(__CODIGO__)
"""


def crear_cli_falso(
    directorio: Path,
    *,
    nombre: str = "fake_claude",
    codigo: int = 0,
    salida: str = "respuesta de prueba",
    stderr: str = "",
    duerme: float = 0.0,
) -> tuple[Path, Path]:
    """Genera un ejecutable falso en `directorio` y devuelve (ejecutable, fichero de registro)."""
    registro = directorio / f"{nombre}.registro.json"
    ejecutable = directorio / nombre
    contenido = (
        SCRIPT_FALSO.replace("__PYTHON__", sys.executable)
        .replace("__REGISTRO__", repr(str(registro)))
        .replace("__DUERME__", repr(duerme))
        .replace("__STDERR__", repr(stderr))
        .replace("__SALIDA__", repr(salida))
        .replace("__CODIGO__", repr(codigo))
    )
    ejecutable.write_text(contenido, encoding="utf-8")
    ejecutable.chmod(0o755)
    return ejecutable, registro


def _leer_registro(registro: Path) -> dict:
    return json.loads(registro.read_text(encoding="utf-8"))


@pytest.fixture
def token() -> str:
    return secrets.token_urlsafe(24)


def _adaptador(ejecutable: Path, token: str, **kwargs) -> ClaudeCliAssistant:
    return ClaudeCliAssistant(cli_path=str(ejecutable), oauth_token=token, **kwargs)


# ADR-0013 (#251): argumentos fijos sin herramientas, sin MCP, sin sesion y con el prompt de sistema del rol
async def test_argumentos_del_cli_son_los_esperados(tmp_path, token):
    ejecutable, registro = crear_cli_falso(tmp_path)

    await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.MANAGER, HISTORIAL, DOCS)

    argv = _leer_registro(registro)["argv"]
    assert argv == ARGV_ESPERADO + [build_system_prompt(AssistantRole.MANAGER)]


# ADR-0013 (#251): la pregunta viaja por stdin y nunca por argv
async def test_pregunta_viaja_por_stdin_y_no_en_argv(tmp_path, token):
    ejecutable, registro = crear_cli_falso(tmp_path)
    pregunta = "PREGUNTA " + secrets.token_urlsafe(10)

    await _adaptador(ejecutable, token).ask(pregunta, AssistantRole.WORKER, HISTORIAL, DOCS)

    datos = _leer_registro(registro)
    assert datos["stdin"] == build_user_prompt(pregunta, HISTORIAL, DOCS)
    assert pregunta not in " ".join(datos["argv"])


# ADR-0013 (#251): el proceso corre en un directorio vacio y distinto del de trabajo del test
async def test_cwd_vacio_y_distinto_del_del_test(tmp_path, token):
    ejecutable, registro = crear_cli_falso(tmp_path)

    await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    datos = _leer_registro(registro)
    assert datos["cwd"] != os.getcwd()
    assert datos["cwd_contenido"] == []


# ADR-0013 (#251): entorno minimo; ninguna variable del proceso llega al CLI salvo PATH, HOME y el token
async def test_entorno_minimo_sin_variables_del_proceso(tmp_path, token, monkeypatch):
    ejecutable, registro = crear_cli_falso(tmp_path)
    variable_ajena = "SECRETO_NO_PERMITIDO_" + secrets.token_hex(4)
    monkeypatch.setenv(variable_ajena, secrets.token_urlsafe(12))

    await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    datos = _leer_registro(registro)
    env = datos["env"]
    # El CLI falso es Python: sin LANG, PEP 538 le inyecta LC_CTYPE a si mismo; no lo envia el adaptador
    assert set(env) - {"LC_CTYPE"} == {"PATH", "HOME", "CLAUDE_CODE_OAUTH_TOKEN"}
    assert variable_ajena not in env
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == token
    assert env["PATH"] == os.environ["PATH"]
    assert env["HOME"] == datos["cwd"]


# Spec #251 (adaptador): la salida se decodifica, se recorta de espacios y se devuelve
async def test_salida_se_devuelve_sin_espacios_sobrantes(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="\n  respuesta util  \n")

    respuesta = await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    assert respuesta == "respuesta util"


# Spec #251 (adaptador): la salida se decodifica como utf-8 con acentos y simbolos
async def test_salida_utf8_con_acentos_se_conserva(tmp_path, token):
    texto = "Ñandú: ¿qué turnos tengo hoy?"
    ejecutable, _ = crear_cli_falso(tmp_path, salida=texto)

    respuesta = await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    assert respuesta == texto


# Spec #251 (adaptador): la salida se recorta a max_output_chars caracteres
async def test_salida_se_recorta_a_max_output_chars(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="hola mundo, esto se recorta")

    respuesta = await _adaptador(ejecutable, token, max_output_chars=10).ask(
        "pregunta", AssistantRole.WORKER, [], []
    )

    assert respuesta == "hola mundo"
    assert len(respuesta) <= 10


# Spec #251 (adaptador): salida mayor que max_output_chars*4 bytes -> AssistantUnavailableException, no se recorta
async def test_salida_mayor_que_el_tope_lanza_no_disponible(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="a" * 1000)

    with pytest.raises(AssistantUnavailableException) as excinfo:
        await _adaptador(ejecutable, token, max_output_chars=10).ask(
            "pregunta", AssistantRole.WORKER, [], []
        )

    assert str(excinfo.value) == MENSAJE_NO_DISPONIBLE


# Spec #251 (adaptador): codigo de salida distinto de cero -> AssistantUnavailableException
async def test_codigo_de_salida_distinto_de_cero_lanza_no_disponible(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, codigo=1, salida="fallo")

    with pytest.raises(AssistantUnavailableException) as excinfo:
        await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    assert str(excinfo.value) == MENSAJE_NO_DISPONIBLE


# Spec #251 (adaptador): salida vacia tras strip -> AssistantUnavailableException
async def test_salida_vacia_lanza_no_disponible(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="   \n")

    with pytest.raises(AssistantUnavailableException):
        await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])


# Spec #251 (adaptador): timeout -> se mata el proceso y se lanza AssistantUnavailableException
async def test_timeout_lanza_no_disponible(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, duerme=5)
    inicio = time.monotonic()

    with pytest.raises(AssistantUnavailableException) as excinfo:
        await _adaptador(ejecutable, token, timeout_seconds=0.5).ask(
            "pregunta", AssistantRole.WORKER, [], []
        )

    assert str(excinfo.value) == MENSAJE_NO_DISPONIBLE
    assert time.monotonic() - inicio < 4


# Spec #251 (adaptador): ejecutable inexistente -> AssistantUnavailableException
async def test_ejecutable_inexistente_lanza_no_disponible(tmp_path, token):
    adaptador = ClaudeCliAssistant(cli_path=str(tmp_path / "no_existe"), oauth_token=token)

    with pytest.raises(AssistantUnavailableException):
        await adaptador.ask("pregunta", AssistantRole.WORKER, [], [])


# ADR-0013 (#251): los logs solo dicen el codigo de salida; ni token, stdout ni stderr
async def test_logs_no_contienen_token_ni_salida(tmp_path, token, caplog):
    marca_salida = "SALIDA-" + secrets.token_urlsafe(10)
    marca_error = "ERROR-" + secrets.token_urlsafe(10)
    ejecutable, _ = crear_cli_falso(tmp_path, codigo=2, salida=marca_salida, stderr=marca_error)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(AssistantUnavailableException):
        await _adaptador(ejecutable, token).ask("pregunta", AssistantRole.WORKER, [], [])

    assert token not in caplog.text
    assert marca_salida not in caplog.text
    assert marca_error not in caplog.text
