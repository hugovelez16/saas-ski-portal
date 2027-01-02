# Asistente

Prefijo: `R-ASI`. Tabla: ninguna. Modelo: ninguno.
Dominio: `backend/src/assistant/domain/assistant.py`.

El asistente de ayuda responde preguntas sobre el funcionamiento de la
aplicacion (ADR-0013). No lee ni escribe datos de empresa ni de usuario y no
ejecuta acciones.

## Campos

No tiene tabla propia ni persiste la conversacion. Peticion
(`POST /api/v2/assistant/ask`):

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `question` | texto | Si | 1 a 2000 caracteres tras recortar espacios |
| `history` | lista | No | Maximo 10 turnos; cada uno con `role` (`user` o `assistant`) y `content` de 1 a 4000 caracteres |
| `device` | texto | No | `mobile` o `desktop` |

Respuesta: `answer` (texto) y `needs_human` (booleano).

## Reglas

### Acceso y entrada

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ASI-01 | Preguntar al asistente sin sesion responde 401 | Cerrado | ADR-0013 | `backend/routers/v2/assistant.py:ask_assistant` |
| R-ASI-02 | Una pregunta vacia o de mas de 2000 caracteres responde 422 | Cerrado | ADR-0013 | `backend/routers/v2/assistant_schemas.py:AssistantAskIn` |
| R-ASI-03 | Un historial de mas de 10 turnos responde 422 | Cerrado | ADR-0013 | `backend/routers/v2/assistant_schemas.py:MAX_HISTORY_TURNS` |
| R-ASI-04 | Un turno del historial vacio, de mas de 4000 caracteres o con un rol distinto de `user` y `assistant` responde 422 | Confirmar | #251 | `backend/routers/v2/assistant_schemas.py:AssistantTurnIn` |

### Contexto que llega al modelo

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ASI-05 | El rol del asistente sale del usuario autenticado segun BD; el cuerpo de la peticion no lo fija | Cerrado | ADR-0013 (R-ACC-03) | `backend/src/assistant/application/ask_assistant.py:AskAssistantUseCase` |
| R-ASI-06 | Un usuario sin rol de PA ni de manager en la empresa activa es tratado como worker | Cerrado | ADR-0013 | `backend/src/assistant/domain/assistant.py:resolve_assistant_role` |
| R-ASI-07 | El tipo de empresa (gestionada o autonoma) solo se envia al modelo si la sesion tiene empresa activa y rol en ella | Cerrado | ADR-0013 (#621) | `backend/routers/v2/assistant_deps.py:get_active_company_is_managed` |
| R-ASI-08 | El contexto que la aplicacion anade sobre el usuario se limita a rol, tipo de empresa y dispositivo: nunca ids, nombres, correos ni nombre de la empresa | Cerrado | ADR-0013 (#621) | `backend/src/assistant/domain/prompt.py:build_system_prompt` |
| R-ASI-09 | Al trabajador no le llegan las secciones de gestor ni de administrador del mapa de pantallas y de las preguntas frecuentes | Cerrado | ADR-0013 (#621), #620 | `backend/src/assistant/infrastructure/markdown_knowledge.py:RESTRICCIONES_MAPA` |
| R-ASI-10 | Al manager no le llegan las secciones de administrador de plataforma del mapa de pantallas y de las preguntas frecuentes | Cerrado | ADR-0013 (#621), #620 | `backend/src/assistant/infrastructure/markdown_knowledge.py:RESTRICCIONES_MAPA` |
| R-ASI-11 | La documentacion que recibe el modelo sale solo de una lista cerrada de ficheros | Confirmar | #252, #619 | `backend/src/assistant/infrastructure/markdown_knowledge.py:ARCHIVOS_DOMINIO`, `ARCHIVOS_RAIZ` |
| R-ASI-12 | Antes de enviar la documentacion se eliminan los ids de regla, codigos HTTP, endpoints y `per_unit` | Confirmar | #619 | `backend/src/assistant/infrastructure/markdown_sanitizer.py:sanear` |

### Respuesta

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ASI-13 | Si el modelo marca que no sabe responder, la respuesta llega sin la marca y con `needs_human` a true | Cerrado | ADR-0013 (#621) | `backend/src/assistant/application/ask_assistant.py:AskAssistantUseCase`, `backend/src/assistant/domain/prompt.py:PERSON_MARK` |
| R-ASI-14 | Si la busqueda no da ningun fragmento de documentacion, la respuesta lleva `needs_human` a true | Cerrado | ADR-0013 (#621) | `backend/src/assistant/application/ask_assistant.py:AskAssistantUseCase` |

### Proveedor

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ASI-15 | Sin proveedor configurado, con un proveedor desconocido o sin token, la pregunta responde 503 | Cerrado | ADR-0013 | `backend/src/assistant/infrastructure/provider.py:build_assistant` |
| R-ASI-16 | El proveedor no dispone de herramientas, MCP ni sesion persistida, y se ejecuta en un directorio vacio con un entorno minimo | Cerrado | ADR-0013 | `backend/src/assistant/infrastructure/claude_cli_assistant.py:ClaudeCliAssistant` |
| R-ASI-17 | Si el proveedor agota `ASSISTANT_TIMEOUT_SECONDS` (45 s por defecto), la pregunta responde 504 | Confirmar | #251 | `backend/src/assistant/infrastructure/claude_cli_assistant.py:ClaudeCliAssistant`, `backend/src/assistant/domain/assistant.py:AssistantTimeoutException` |
| R-ASI-18 | Si el proveedor falla, no devuelve texto o supera el tamano maximo de salida, la pregunta responde 503 | Confirmar | #251 | `backend/src/assistant/domain/assistant.py:AssistantUnavailableException` |
| R-ASI-19 | La respuesta se recorta a `ASSISTANT_MAX_OUTPUT_CHARS` caracteres (8000 por defecto) | Confirmar | #251 | `backend/src/assistant/infrastructure/claude_cli_assistant.py:ClaudeCliAssistant` |
| R-ASI-20 | Con `ASSISTANT_MAX_CONCURRENCY` procesos en curso (4 por defecto, por proceso uvicorn), una pregunta mas responde 503 sin esperar | Cerrado | ADR-0013 (#268) | `backend/src/assistant/infrastructure/claude_cli_assistant.py:ClaudeCliAssistant`; objetivo (hoy se crea un adaptador, con su propio contador, por peticion) |
| R-ASI-21 | Los logs del proveedor nunca contienen el token, la pregunta ni la respuesta | Cerrado | ADR-0013 | `backend/src/assistant/infrastructure/claude_cli_assistant.py:ClaudeCliAssistant` |

### Limite por usuario

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ASI-22 | Un usuario que supera el limite por minuto (10 por defecto) recibe 429 con `Retry-After` y no se llama al proveedor | Confirmar | #253 | `backend/src/assistant/infrastructure/rate_limiter.py:AssistantRateLimiter` |
| R-ASI-23 | Un usuario que supera el limite por dia (100 por defecto) recibe 429 con `Retry-After` y no se llama al proveedor | Confirmar | #253 | `backend/src/assistant/infrastructure/rate_limiter.py:AssistantRateLimiter` |
| R-ASI-24 | Si Redis no responde al contar el limite, la pregunta responde 503 | Confirmar | #253 | `backend/src/assistant/domain/rate_limit.py:AssistantRateLimiterPort` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| El cuerpo incluye `role` o `is_managed` | Se ignoran | R-ASI-05, R-ASI-07 |
| PA sin empresa activa | Rol de administrador de plataforma, sin tipo de empresa | R-ASI-07 |
| Pregunta ajena a la documentacion | 200 con `needs_human: true` | R-ASI-14 |
| El modelo responde solo con la marca | Frase de derivacion a una persona y `needs_human: true` | R-ASI-13 |
| Undecima pregunta en un minuto | 429 con `Retry-After` | R-ASI-22 |
| Sin `ASSISTANT_PROVIDER` | 503 | R-ASI-15 |
| Pregunta durante una suplantacion | 403 | R-ACC-66 |

## Relacion con otras entidades

- Acceso (`acceso.md`): R-ACC-03 (rol desde BD) y R-ACC-66 (solo lectura en
  suplantacion). R-ACC-112 deja al asistente fuera de la validacion de
  surrogates (`acceso-entrada.md`).
- Empresa (`empresa.md`): el modo gestionada o autonoma es `is_managed`.
