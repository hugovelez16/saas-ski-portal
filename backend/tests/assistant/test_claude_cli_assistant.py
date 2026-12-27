"""Adaptador ClaudeCliAssistant (#251) probado con un ejecutable falso generado en tmp_path.

Reglas: ADR-0013 (CLI sin herramientas, sin sesion, entorno minimo, pregunta por stdin, sin secretos en logs).
El ejecutable falso es un script Python con shebang al interprete del test; registra argv, cwd, entorno
y stdin en un JSON y luego escribe la respuesta indicada en stdout.
"""

import asyncio
import json
import logging
import os
import secrets
import signal
import sys
import time
from pathlib import Path

import pytest
from src.assistant.domain.assistant import (
    AssistantRole,
    AssistantTimeoutException,
    AssistantUnavailableException,
    ConversationTurn,
)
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


SCRIPT_CONTADOR = """#!__PYTHON__
import sys
import time

with open(__CONTADOR__, "a", encoding="utf-8") as f:
    f.write("x")
time.sleep(__DUERME__)
sys.stdout.write(__SALIDA__)
"""

SCRIPT_PID = """#!__PYTHON__
import os
import time

tmp = __PIDFILE__ + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(str(os.getpid()))
os.replace(tmp, __PIDFILE__)
time.sleep(__DUERME__)
"""


def crear_cli_contador(directorio: Path, *, duerme: float = 1.0, salida: str = "respuesta de prueba") -> Path:
    """Ejecutable falso que anade una marca a `invocaciones.txt` al arrancar, duerme y responde."""
    contador = directorio / "invocaciones.txt"
    ejecutable = directorio / "fake_claude"
    contenido = (
        SCRIPT_CONTADOR.replace("__PYTHON__", sys.executable)
        .replace("__CONTADOR__", repr(str(contador)))
        .replace("__DUERME__", repr(duerme))
        .replace("__SALIDA__", repr(salida))
    )
    ejecutable.write_text(contenido, encoding="utf-8")
    ejecutable.chmod(0o755)
    return ejecutable


def crear_cli_pid(directorio: Path, pidfile: Path, *, duerme: float) -> Path:
    """Ejecutable falso que escribe su PID en `pidfile` y duerme."""
    ejecutable = directorio / "fake_claude"
    contenido = (
        SCRIPT_PID.replace("__PYTHON__", sys.executable)
        .replace("__PIDFILE__", repr(str(pidfile)))
        .replace("__DUERME__", repr(duerme))
    )
    ejecutable.write_text(contenido, encoding="utf-8")
    ejecutable.chmod(0o755)
    return ejecutable


def contar_invocaciones(contador: Path) -> int:
    return len(contador.read_text(encoding="utf-8")) if contador.exists() else 0


async def esperar_hasta(condicion, limite: float = 5.0) -> None:
    fin = time.monotonic() + limite
    while not condicion():
        if time.monotonic() > fin:
            raise AssertionError("se agoto el tiempo esperando al proceso del CLI falso")
        await asyncio.sleep(0.02)


def proceso_vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # Un zombi ya no ejecuta nada; /proc lo marca con el estado Z
    try:
        estado = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    return estado.rsplit(")", 1)[1].split()[0] != "Z"


async def proceso_terminado(pid: int, limite: float = 5.0) -> bool:
    fin = time.monotonic() + limite
    while proceso_vivo(pid):
        if time.monotonic() > fin:
            return False
        await asyncio.sleep(0.05)
    return True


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


# Spec #629 (adaptador): timeout -> se mata el proceso y se lanza AssistantTimeoutException (504), no AssistantUnavailableException
async def test_timeout_lanza_asistente_timeout(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, duerme=5)
    inicio = time.monotonic()

    with pytest.raises(AssistantTimeoutException) as excinfo:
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


# Spec #268 (tope global): con max_concurrency=1 y una llamada en curso, la segunda se rechaza de inmediato sin lanzar proceso
async def test_segunda_llamada_con_tope_alcanzado_no_lanza_proceso(tmp_path, token):
    ejecutable = crear_cli_contador(tmp_path, duerme=1.0, salida="primera")
    contador = tmp_path / "invocaciones.txt"
    adaptador = _adaptador(ejecutable, token, max_concurrency=1)
    primera = asyncio.create_task(adaptador.ask("pregunta", AssistantRole.WORKER, [], []))
    await esperar_hasta(lambda: contar_invocaciones(contador) == 1)

    inicio = time.monotonic()
    with pytest.raises(AssistantUnavailableException) as excinfo:
        await adaptador.ask("pregunta", AssistantRole.WORKER, [], [])

    assert time.monotonic() - inicio < 0.5
    assert str(excinfo.value) == MENSAJE_NO_DISPONIBLE
    assert await primera == "primera"
    assert contar_invocaciones(contador) == 1


# Spec #268 (liberacion): tras cualquier fallo el hueco se libera y una llamada posterior con CLI valido funciona
@pytest.mark.parametrize(
    "fallo",
    ["codigo_distinto_de_cero", "timeout", "salida_excesiva", "ejecutable_inexistente"],
)
async def test_hueco_se_libera_tras_un_fallo(tmp_path, token, fallo):
    ejecutable = tmp_path / "fake_claude"
    kwargs: dict = {}
    # Spec #629: el timeout lanza AssistantTimeoutException; el resto de fallos, AssistantUnavailableException
    esperada = AssistantUnavailableException
    if fallo == "codigo_distinto_de_cero":
        crear_cli_falso(tmp_path, codigo=1, salida="fallo")
    elif fallo == "timeout":
        crear_cli_falso(tmp_path, duerme=5)
        kwargs["timeout_seconds"] = 0.5
        esperada = AssistantTimeoutException
    elif fallo == "salida_excesiva":
        crear_cli_falso(tmp_path, salida="a" * 1000)
        kwargs["max_output_chars"] = 10
    # ejecutable_inexistente: el fichero todavia no existe

    adaptador = _adaptador(ejecutable, token, max_concurrency=1, **kwargs)
    with pytest.raises(esperada):
        await adaptador.ask("pregunta", AssistantRole.WORKER, [], [])

    crear_cli_falso(tmp_path, salida="ok")
    assert await adaptador.ask("pregunta", AssistantRole.WORKER, [], []) == "ok"


# Spec #268 (cancelacion): cancelar la llamada mata el proceso hijo y libera el hueco
async def test_cancelar_la_llamada_mata_el_proceso_y_libera_el_hueco(tmp_path, token):
    pidfile = tmp_path / "pid.txt"
    ejecutable = crear_cli_pid(tmp_path, pidfile, duerme=60)
    adaptador = _adaptador(ejecutable, token, max_concurrency=1)
    tarea = asyncio.create_task(adaptador.ask("pregunta", AssistantRole.WORKER, [], []))
    await esperar_hasta(pidfile.exists)
    pid = int(pidfile.read_text(encoding="utf-8"))

    try:
        tarea.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarea
        assert await proceso_terminado(pid), "el proceso hijo sigue vivo tras cancelar la llamada"
    finally:
        if proceso_vivo(pid):
            os.kill(pid, signal.SIGKILL)

    crear_cli_falso(tmp_path, salida="tras cancelar")
    assert await adaptador.ask("pregunta", AssistantRole.WORKER, [], []) == "tras cancelar"


# #621 (adaptador): el prompt de sistema recibe el modo de empresa y el dispositivo de la llamada
async def test_prompt_de_sistema_recibe_modo_de_empresa_y_dispositivo(tmp_path, token):
    from src.assistant.domain.assistant import CompanyMode, Device

    ejecutable, registro = crear_cli_falso(tmp_path)

    await _adaptador(ejecutable, token).ask(
        "pregunta",
        AssistantRole.WORKER,
        HISTORIAL,
        DOCS,
        company_mode=CompanyMode.MANAGED,
        device=Device.MOBILE,
    )

    argv = _leer_registro(registro)["argv"]
    esperado = build_system_prompt(AssistantRole.WORKER, CompanyMode.MANAGED, Device.MOBILE)
    assert argv == ARGV_ESPERADO + [esperado]
    assert esperado != build_system_prompt(AssistantRole.WORKER)
