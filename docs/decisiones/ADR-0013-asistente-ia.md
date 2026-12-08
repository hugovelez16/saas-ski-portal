# ADR-0013: Asistente de ayuda con `claude -p` detras de un puerto

Estado: Aceptada (2026-12-06). Puerto, adaptador `claude -p`, caso de uso y
endpoint: implementados (#251). CLI en la imagen y guia de credencial y
despliegue: `docs/operaciones/asistente.md` (#255). Fuentes de conocimiento
(#252), limite de peticiones (#253) e interfaz (#254): ver sus issues (issue
paraguas #182).

## Contexto

Se quiere un asistente que responda dudas sobre el funcionamiento de la
aplicacion a trabajadores, gestores y al administrador de plataforma (PA). La
decision de proveedor (#182) fue usar Claude Code no interactivo autenticado
con el token de una suscripcion, sin descartar pasar despues a la API de
Anthropic con API key. El backend no debe quedar acoplado a ninguno de los dos.

## Decision

- **Contexto propio** `backend/src/assistant/` (ADR-0006). El dominio define
  `AssistantPort.ask(question, role, history, context_docs) -> str`, los roles
  `worker`, `manager` y `platform_admin`, el prompt de sistema y el formato de
  la pregunta. No importa FastAPI ni `subprocess`.
- **Adaptador `ClaudeCliAssistant`**: ejecuta `claude -p` sin shell, con la
  pregunta por la entrada estandar (nunca en argv), `cwd` en un directorio
  temporal vacio, `--tools ""` (sin herramientas: no lee ficheros ni ejecuta
  nada), sin MCP, sin comandos ni ajustes locales y sin persistir la sesion.
  Entorno minimo (`PATH`, `HOME` temporal y `CLAUDE_CODE_OAUTH_TOKEN`),
  timeout configurable y salida recortada. Los logs solo registran el codigo
  de salida o el timeout; nunca el token, la pregunta ni la respuesta.
- **Seleccion por configuracion**: `ASSISTANT_PROVIDER=claude_cli` elige el
  adaptador. Sin proveedor, con un valor desconocido o sin token, el endpoint
  responde 503. Un adaptador de API key se anade como otro valor de
  `ASSISTANT_PROVIDER` sin tocar dominio ni aplicacion. Variables:
  `ASSISTANT_PROVIDER`, `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CLI_PATH`,
  `ASSISTANT_TIMEOUT_SECONDS`, `ASSISTANT_MAX_OUTPUT_CHARS`,
  `ASSISTANT_MAX_CONCURRENCY`.
- **Tope global de procesos** (#268): un semaforo en memoria dentro de
  `ClaudeCliAssistant` limita los `claude` en curso (defecto 4). No es
  bloqueante: al agotarse, la peticion responde 503 sin cola ni espera y sin
  lanzar proceso. El hueco se libera siempre (exito, timeout, error, salida
  excesiva o cancelacion); si la peticion se cancela, el proceso se mata. El
  tope es por proceso uvicorn: sin Redis, y con varios workers habria que
  coordinarlo. El limite por usuario (#253) no cubre la concurrencia global:
  un usuario dentro de su cupo puede agotar el tope si hay muchas peticiones
  a la vez.
- **Rol desde BD** (R-ACC-02, R-ACC-03): `AskAssistantUseCase` deriva el rol
  del usuario autenticado (`is_platform_admin` y `active_role` que fija
  `auth._attach_context`); el cuerpo de la peticion no puede forzarlo. Sin
  rol de empresa se trata como `worker` (menor privilegio).
- **Minimo de datos**: al modelo solo llegan la pregunta, el rol, el historial
  acotado que envia el frontend y fragmentos de documentacion. Ni ids, ni
  nombres, ni correos, ni datos de la empresa. Sin persistencia ni tabla.
- **Endpoint** `POST /api/v2/assistant/ask` con sesion obligatoria; pregunta
  de hasta 2000 caracteres e historial de hasta 10 turnos.

## Consecuencias

- El token de suscripcion es una credencial mas del `.env`; no se escribe en
  el repo ni en logs. Su alta en la imagen y en el despliegue es #255.
- El consumo depende de los limites de la suscripcion; el limite por usuario
  (#253) evita que un usuario los agote.
- Pasar a API key es un adaptador nuevo y un cambio de configuracion; si la
  suscripcion deja de permitir este uso, es la salida prevista.
- `claude -p` arranca un proceso por pregunta: la latencia es de segundos y se
  acota con el timeout.
