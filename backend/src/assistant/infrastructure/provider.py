"""Seleccion del proveedor del asistente por configuracion (#251).

Variables: ASSISTANT_PROVIDER (vacio o ausente = no configurado), CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CLI_PATH,
ASSISTANT_TIMEOUT_SECONDS, ASSISTANT_MAX_OUTPUT_CHARS y ASSISTANT_MAX_CONCURRENCY (#268). Sin configuracion
valida el asistente no responde.
"""

import math
import os
from collections.abc import Mapping

from src.assistant.domain.assistant import AssistantNotConfiguredException, AssistantPort
from src.assistant.infrastructure.claude_cli_assistant import ClaudeCliAssistant

MENSAJE_NO_CONFIGURADO = "El asistente de ayuda no esta configurado"


def build_assistant(env: Mapping[str, str] | None = None) -> AssistantPort:
    """Construye el proveedor indicado por `ASSISTANT_PROVIDER`. Por defecto lee `os.environ`."""
    valores = os.environ if env is None else env
    proveedor = valores.get("ASSISTANT_PROVIDER", "").strip()
    if proveedor == "claude_cli":
        return _build_claude_cli(valores)
    raise AssistantNotConfiguredException(MENSAJE_NO_CONFIGURADO)


def _build_claude_cli(valores: Mapping[str, str]) -> AssistantPort:
    token = valores.get("CLAUDE_CODE_OAUTH_TOKEN", "")
    if not token.strip():
        raise AssistantNotConfiguredException(MENSAJE_NO_CONFIGURADO)
    timeout_seconds = _leer_numero(valores, "ASSISTANT_TIMEOUT_SECONDS", "60", float)
    max_output_chars = _leer_numero(valores, "ASSISTANT_MAX_OUTPUT_CHARS", "8000", int)
    max_concurrency = _leer_numero(valores, "ASSISTANT_MAX_CONCURRENCY", "4", int)
    return ClaudeCliAssistant(
        cli_path=valores.get("CLAUDE_CLI_PATH", "").strip() or "claude",
        oauth_token=token,
        timeout_seconds=timeout_seconds,
        max_output_chars=max_output_chars,
        max_concurrency=max_concurrency,
    )


def _leer_numero(valores: Mapping[str, str], clave: str, defecto: str, tipo):
    """Lee un numero finito y positivo; si no es numerico, no es finito o no es positivo, no es valido."""
    bruto = valores.get(clave, "").strip() or defecto
    try:
        numero = tipo(bruto)
    except ValueError:
        raise AssistantNotConfiguredException(MENSAJE_NO_CONFIGURADO) from None
    if not math.isfinite(numero) or numero <= 0:
        raise AssistantNotConfiguredException(MENSAJE_NO_CONFIGURADO)
    return numero
