"""Seleccion del proveedor del asistente (#251): build_assistant y sus variables de entorno.

Reglas: ADR-0013 (proveedor configurable por entorno; sin configuracion el asistente no responde).
Las variables se pasan como mapping para no depender del entorno real del proceso.
"""

import asyncio
import os
import secrets

import pytest
from src.assistant.domain.assistant import (
    AssistantNotConfiguredException,
    AssistantRole,
    AssistantTimeoutException,
    AssistantUnavailableException,
    ConversationTurn,
)
from src.assistant.infrastructure.claude_cli_assistant import ClaudeCliAssistant
from src.assistant.infrastructure.provider import build_assistant

from tests.assistant.test_claude_cli_assistant import (
    contar_invocaciones,
    crear_cli_contador,
    crear_cli_falso,
    esperar_hasta,
)

MENSAJE_NO_CONFIGURADO = "El asistente de ayuda no esta configurado"


@pytest.fixture
def token() -> str:
    return secrets.token_urlsafe(24)


def _env_claude_cli(token: str, **extra: str) -> dict[str, str]:
    return {"ASSISTANT_PROVIDER": "claude_cli", "CLAUDE_CODE_OAUTH_TOKEN": token, **extra}


# Spec #251 (provider): sin ASSISTANT_PROVIDER el asistente no esta configurado
def test_sin_proveedor_no_esta_configurado():
    with pytest.raises(AssistantNotConfiguredException) as excinfo:
        build_assistant({})

    assert str(excinfo.value) == MENSAJE_NO_CONFIGURADO


# Spec #251 (provider): ASSISTANT_PROVIDER vacio equivale a no configurado
def test_proveedor_vacio_no_esta_configurado():
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant({"ASSISTANT_PROVIDER": ""})


# Spec #251 (provider): un proveedor desconocido no esta configurado
def test_proveedor_desconocido_no_esta_configurado():
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant({"ASSISTANT_PROVIDER": "proveedor_inventado"})


# Spec #251 (provider): claude_cli sin token no esta configurado
def test_claude_cli_sin_token_no_esta_configurado():
    with pytest.raises(AssistantNotConfiguredException) as excinfo:
        build_assistant({"ASSISTANT_PROVIDER": "claude_cli"})

    assert str(excinfo.value) == MENSAJE_NO_CONFIGURADO


# Spec #251 (provider): claude_cli con token vacio no esta configurado
def test_claude_cli_con_token_vacio_no_esta_configurado():
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant({"ASSISTANT_PROVIDER": "claude_cli", "CLAUDE_CODE_OAUTH_TOKEN": ""})


# Spec #251 (provider): un timeout no numerico invalida la configuracion
def test_timeout_no_numerico_no_esta_configurado(token):
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant(_env_claude_cli(token, ASSISTANT_TIMEOUT_SECONDS="abc"))


# Spec #251 (provider): un maximo de caracteres no numerico invalida la configuracion
def test_max_output_chars_no_numerico_no_esta_configurado(token):
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant(_env_claude_cli(token, ASSISTANT_MAX_OUTPUT_CHARS="abc"))


# Spec #251 (provider): un timeout no finito (nan o inf) invalida la configuracion
@pytest.mark.parametrize("valor", ["nan", "inf"])
def test_timeout_no_finito_no_esta_configurado(token, valor):
    with pytest.raises(AssistantNotConfiguredException):
        build_assistant(_env_claude_cli(token, ASSISTANT_TIMEOUT_SECONDS=valor))


# Spec #251 (provider): con claude_cli y token se construye el adaptador de CLI
def test_claude_cli_con_token_devuelve_adaptador(token):
    assistant = build_assistant(_env_claude_cli(token))

    assert isinstance(assistant, ClaudeCliAssistant)


# Spec #251 (provider): por defecto se lee os.environ cuando no se pasa mapping
def test_sin_mapping_lee_el_entorno_del_proceso(monkeypatch):
    monkeypatch.setenv("ASSISTANT_PROVIDER", "")

    with pytest.raises(AssistantNotConfiguredException):
        build_assistant()


# Spec #251 (provider): el mapping recibido tiene prioridad sobre el entorno del proceso
def test_mapping_explicito_ignora_el_entorno_del_proceso(monkeypatch, token):
    monkeypatch.setenv("ASSISTANT_PROVIDER", "claude_cli")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", token)

    with pytest.raises(AssistantNotConfiguredException):
        build_assistant({})


# Spec #251 (provider): CLAUDE_CLI_PATH indica el ejecutable que se lanza
async def test_claude_cli_path_indica_el_ejecutable(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="desde ruta explicita")
    assistant = build_assistant(_env_claude_cli(token, CLAUDE_CLI_PATH=str(ejecutable)))

    respuesta = await assistant.ask("pregunta", AssistantRole.WORKER, [ConversationTurn("user", "hola")], [])

    assert respuesta == "desde ruta explicita"


# Spec #251 (provider): sin CLAUDE_CLI_PATH se usa "claude" del PATH
async def test_claude_cli_por_defecto_busca_claude_en_el_path(tmp_path, token, monkeypatch):
    crear_cli_falso(tmp_path, nombre="claude", salida="desde path")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}")
    assistant = build_assistant(_env_claude_cli(token))

    respuesta = await assistant.ask("pregunta", AssistantRole.WORKER, [], [])

    assert respuesta == "desde path"


# Spec #251 (provider): ASSISTANT_TIMEOUT_SECONDS se aplica al lanzar el proceso
# Spec #629 (provider): agotar ASSISTANT_TIMEOUT_SECONDS lanza AssistantTimeoutException (504)
async def test_timeout_configurado_se_aplica(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, duerme=5)
    assistant = build_assistant(
        _env_claude_cli(token, CLAUDE_CLI_PATH=str(ejecutable), ASSISTANT_TIMEOUT_SECONDS="0.5")
    )

    with pytest.raises(AssistantTimeoutException):
        await assistant.ask("pregunta", AssistantRole.WORKER, [], [])


# Spec #251 (provider): ASSISTANT_MAX_OUTPUT_CHARS se aplica a la salida
async def test_max_output_chars_configurado_se_aplica(tmp_path, token):
    ejecutable, _ = crear_cli_falso(tmp_path, salida="abcdefgh")
    assistant = build_assistant(
        _env_claude_cli(token, CLAUDE_CLI_PATH=str(ejecutable), ASSISTANT_MAX_OUTPUT_CHARS="5")
    )

    respuesta = await assistant.ask("pregunta", AssistantRole.WORKER, [], [])

    assert respuesta == "abcde"


# Spec #268 (provider): ASSISTANT_MAX_CONCURRENCY no numerico, cero o negativo invalida la configuracion
@pytest.mark.parametrize("valor", ["abc", "0", "-1"])
def test_max_concurrency_invalido_no_esta_configurado(token, valor):
    with pytest.raises(AssistantNotConfiguredException) as excinfo:
        build_assistant(_env_claude_cli(token, ASSISTANT_MAX_CONCURRENCY=valor))

    assert str(excinfo.value) == MENSAJE_NO_CONFIGURADO


# Spec #268 (provider): ASSISTANT_MAX_CONCURRENCY=1 se aplica: con una llamada en curso la segunda no esta disponible
async def test_max_concurrency_configurado_se_aplica(tmp_path, token):
    ejecutable = crear_cli_contador(tmp_path, duerme=1.0, salida="primera")
    contador = tmp_path / "invocaciones.txt"
    assistant = build_assistant(
        _env_claude_cli(token, CLAUDE_CLI_PATH=str(ejecutable), ASSISTANT_MAX_CONCURRENCY="1")
    )
    primera = asyncio.create_task(assistant.ask("pregunta", AssistantRole.WORKER, [], []))
    await esperar_hasta(lambda: contar_invocaciones(contador) == 1)

    with pytest.raises(AssistantUnavailableException):
        await assistant.ask("pregunta", AssistantRole.WORKER, [], [])

    assert await primera == "primera"


# Spec #268 (provider): sin ASSISTANT_MAX_CONCURRENCY el tope por defecto es 4 llamadas en curso
async def test_max_concurrency_por_defecto_es_cuatro(tmp_path, token):
    ejecutable = crear_cli_contador(tmp_path, duerme=1.0, salida="ok")
    contador = tmp_path / "invocaciones.txt"
    assistant = build_assistant(_env_claude_cli(token, CLAUDE_CLI_PATH=str(ejecutable)))
    tareas = [asyncio.create_task(assistant.ask("pregunta", AssistantRole.WORKER, [], [])) for _ in range(4)]
    await esperar_hasta(lambda: contar_invocaciones(contador) == 4)

    with pytest.raises(AssistantUnavailableException):
        await assistant.ask("pregunta", AssistantRole.WORKER, [], [])

    assert await asyncio.gather(*tareas) == ["ok"] * 4


# Issue #622 (timeout): sin ASSISTANT_TIMEOUT_SECONDS el proveedor usa 45 s, por debajo del timeout del cliente (50 s)
def test_timeout_por_defecto_es_45(token):
    assistant = build_assistant(_env_claude_cli(token))

    assert isinstance(assistant, ClaudeCliAssistant)
    assert assistant._timeout_seconds == 45


# Issue #622 (timeout): el adaptador de CLI usa 45 s por defecto si no se le pasa timeout
def test_claude_cli_assistant_timeout_por_defecto_es_45(token):
    assistant = ClaudeCliAssistant(cli_path="claude", oauth_token=token)

    assert assistant._timeout_seconds == 45
