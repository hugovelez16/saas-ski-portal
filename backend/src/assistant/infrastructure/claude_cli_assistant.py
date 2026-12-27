"""Adaptador del asistente sobre el CLI de Claude Code (#251).

Reglas: ADR-0013. El CLI corre sin herramientas, sin MCP, sin sesion y sin slash commands, en un directorio
vacio y con un entorno minimo. La pregunta viaja por stdin, nunca por argv. La salida se lee por bloques y
se corta al superar el tope. Los logs no contienen token, stdin, stdout ni stderr.

Tope global de procesos (#268): un semaforo en memoria, por proceso uvicorn, limita los `claude` en curso.
Si se agota, la llamada falla de inmediato (503) sin cola ni espera. El hueco se libera siempre y el proceso
se mata si la peticion se cancela.
"""

import asyncio
import logging
import os
import tempfile
from asyncio.subprocess import DEVNULL, PIPE

from src.assistant.domain.assistant import (
    AssistantPort,
    AssistantRole,
    AssistantTimeoutException,
    AssistantUnavailableException,
    CompanyMode,
    ConversationTurn,
    Device,
)
from src.assistant.domain.prompt import build_system_prompt, build_user_prompt

logger = logging.getLogger(__name__)

MENSAJE_NO_DISPONIBLE = "El asistente no esta disponible en este momento"
_PATH_POR_DEFECTO = "/usr/local/bin:/usr/bin:/bin"
_TAMANO_BLOQUE = 4096
_BYTES_POR_CARACTER = 4


class ClaudeCliAssistant(AssistantPort):
    """Obtiene la respuesta ejecutando el CLI `claude` en modo de impresion."""

    def __init__(
        self,
        *,
        cli_path: str,
        oauth_token: str,
        timeout_seconds: float = 45.0,
        max_output_chars: int = 8000,
        max_concurrency: int = 4,
    ):
        self._cli_path = cli_path
        self._oauth_token = oauth_token
        self._timeout_seconds = timeout_seconds
        self._max_output_chars = max_output_chars
        self._cupo = asyncio.Semaphore(max_concurrency)

    async def ask(
        self,
        question: str,
        role: AssistantRole,
        history: list[ConversationTurn],
        context_docs: list[str],
        company_mode: CompanyMode | None = None,
        device: Device | None = None,
    ) -> str:
        if self._cupo.locked():
            logger.warning("[WARNING] Tope de procesos del asistente alcanzado")
            raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE)
        await self._cupo.acquire()
        try:
            entrada = build_user_prompt(question, history, context_docs).encode("utf-8")
            with tempfile.TemporaryDirectory() as directorio:
                env = {
                    "PATH": os.environ.get("PATH", _PATH_POR_DEFECTO),
                    "HOME": directorio,
                    "CLAUDE_CODE_OAUTH_TOKEN": self._oauth_token,
                }
                argumentos = [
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
                    build_system_prompt(role, company_mode, device),
                ]
                try:
                    proceso = await asyncio.create_subprocess_exec(
                        self._cli_path,
                        *argumentos,
                        stdin=PIPE,
                        stdout=PIPE,
                        stderr=DEVNULL,
                        cwd=directorio,
                        env=env,
                    )
                except OSError:
                    logger.warning("[ERROR] No se pudo lanzar el CLI del asistente")
                    raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE) from None

                try:
                    salida = await asyncio.wait_for(self._intercambiar(proceso, entrada), self._timeout_seconds)
                except TimeoutError:
                    await self._terminar(proceso)
                    logger.warning("[ERROR] Timeout del CLI del asistente")
                    raise AssistantTimeoutException(MENSAJE_NO_DISPONIBLE) from None
                finally:
                    # Si la peticion se cancela, el proceso no puede quedar vivo.
                    await self._terminar(proceso)

            if proceso.returncode != 0:
                logger.warning("[ERROR] El CLI del asistente termino con codigo %s", proceso.returncode)
                raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE)

            texto = salida.decode("utf-8", errors="replace").strip()
            if not texto:
                logger.warning("[ERROR] El CLI del asistente devolvio salida vacia")
                raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE)
            return texto[: self._max_output_chars]
        finally:
            self._cupo.release()

    async def _intercambiar(self, proceso, entrada: bytes) -> bytes:
        """Escribe la pregunta en stdin y lee stdout por bloques hasta el tope. Va dentro del timeout."""
        try:
            proceso.stdin.write(entrada)
            await proceso.stdin.drain()
            proceso.stdin.close()
        except (BrokenPipeError, ConnectionResetError):
            await self._terminar(proceso)
            logger.warning("[ERROR] El CLI del asistente cerro la entrada antes de tiempo")
            raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE) from None

        tope_bytes = self._max_output_chars * _BYTES_POR_CARACTER
        acumulado = bytearray()
        while bloque := await proceso.stdout.read(_TAMANO_BLOQUE):
            acumulado.extend(bloque)
            if len(acumulado) > tope_bytes:
                await self._terminar(proceso)
                logger.warning("[ERROR] El CLI del asistente supero el tamano maximo de salida")
                raise AssistantUnavailableException(MENSAJE_NO_DISPONIBLE)

        await proceso.wait()
        return bytes(acumulado)

    @staticmethod
    async def _terminar(proceso) -> None:
        if proceso.returncode is None:
            proceso.kill()
        await proceso.wait()
