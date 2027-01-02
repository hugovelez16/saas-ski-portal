# Contexto assistant (asistente de ayuda)

Responsabilidad: responder preguntas de ayuda sobre el funcionamiento de la aplicacion (#251). El
asistente no lee ni escribe datos de empresa ni de usuario, no ejecuta acciones y su rol efectivo sale
de BD (ADR-0013).

Estructura: `domain/` (`AssistantRole`, `ConversationTurn`, puertos, `resolve_assistant_role`,
excepciones, prompts en `prompt.py` y puerto del limite en `rate_limit.py`); `application/`
(`AskAssistantUseCase`); `infrastructure/` (`ClaudeCliAssistant`, `build_assistant` en
`provider.py`; `MarkdownKnowledgeSource` y `build_knowledge_source` en `markdown_knowledge.py`;
`AssistantRateLimiter` y `build_assistant_rate_limiter` en `rate_limiter.py`).

## Reglas

- `R-ACC-02` y `R-ACC-03` (`docs/dominio/acceso.md`): la identidad y el rol de plataforma llegan de BD
  (`auth._attach_context`); el cuerpo de la peticion nunca fija el rol.
- ADR-0013 (`docs/decisiones/ADR-0013-asistente-ia.md`): rol con menor privilegio (solo `manager` y
  administrador de plataforma elevan el rol), CLI sin herramientas ni sesion, entorno minimo y pregunta
  por stdin.
- El adaptador nunca registra en logs el token, la pregunta, stdout ni stderr.

## Puertos

- Expone: `AssistantPort` (`ask(question, role, history, context_docs, company_mode=None, device=None)`),
  `KnowledgeSourcePort` (`find_relevant(question, role)`) y el resultado `AssistantReply` (`answer`,
  `needs_human`). `CompanyMode` (`managed`/`autonomous`) y `Device` (`mobile`/`desktop`) son enums del dominio (#621).
- Al modelo llegan solo el rol, el tipo de empresa y el dispositivo, nunca ids, nombres ni correos. El
  caso de uso quita la marca de persona del texto y pone `needs_human` a True si la marca aparece o si no hay
  documentacion (#621).
- En el mapa de pantallas, la seccion `## Gestor (manager)` no llega a `worker` y la de
  `## Administrador de plataforma` no llega a `worker` ni a `manager` (`RESTRICCIONES_MAPA`, #621). Solo afecta al mapa.
- `KnowledgeSourcePort` lo implementa `MarkdownKnowledgeSource` (#252) sobre la lista cerrada de
  `knowledge/` (siete ficheros de `dominio/` en `ARCHIVOS_DOMINIO`, `glosario.md`, `planes-y-precios.md` y
  `producto/mapa-de-pantallas.md`, #328: rutas y menus reales por rol; el prompt base obliga a citar solo
  lo que la documentacion incluya). De `dominio/` solo salen las filas de regla, salvo las del catalogo de eventos de auditoria, cuya regla empieza por `` `accion.nombre`: `` o `` `accion.nombre` y `otra` `` ( `RE_CATALOGO_AUDITORIA`, #790), y todo texto se sanea en
  `markdown_sanitizer.py` (sin ids de regla, codigos HTTP, endpoints ni `per_unit`, #619). Cada fragmento
  se recorta a 1200 caracteres. Si el directorio no existe devuelve `[]`. Parsea una vez por proceso;
  `get_knowledge_source` esta cacheado.
- Excepciones: `AssistantNotConfiguredException` y `AssistantUnavailableException`, que heredan de
  `ServiceUnavailableException` y responden 503. `AssistantTimeoutException` hereda de
  `GatewayTimeoutException` y responde 504 solo cuando el proveedor agota `ASSISTANT_TIMEOUT_SECONDS`.
- `AssistantRateLimiterPort` (`check(user_id)`): puerto del limite por usuario (#253). Lanza
  `RateLimitExceededException` con `retry_after` o `ServiceUnavailableException`.
- Adaptador `AssistantRateLimiter` (`infrastructure/rate_limiter.py`): usa el puerto generico
  `RateLimiterPort` de `src.access` con `RedisRateLimiter` (ventana fija, R-ACC-90). Claves
  `assistant:rate:minute:{user_id}` (ventana 60 s) y `assistant:rate:day:{user_id}` (ventana 86400 s).
  Se comprueban ambas en cada peticion; la cuenta es por usuario autenticado, no por IP ni por cuerpo.

## Endpoint

- `POST /api/v2/assistant/ask` (`backend/routers/v2/assistant.py`). Cuerpo: `question` (1 a 2000
  caracteres tras recortar) e `history` (maximo 10 turnos de `user` o `assistant`, de 1 a 4000
  caracteres), y `device` opcional (`mobile` o `desktop`). Respuesta: `{"answer": "...", "needs_human": false}`.
  El modo de empresa sale de la empresa activa de la sesion, nunca del cuerpo.
- Codigos: 200, 401 sin sesion, 422 por validacion, 429 si el usuario supera el limite por minuto o por
  dia (cabecera `Retry-After` con los segundos hasta reintentar; el asistente no se llama), 503 si el
  proveedor no esta configurado, falla, o si Redis no responde al contar el limite (R-ACC-91), y 504 si
  el proveedor agota el tiempo (`ASSISTANT_TIMEOUT_SECONDS`).
- Esquemas en `backend/routers/v2/assistant_schemas.py`. Dependencias en `backend/routers/v2/deps.py`
  (`get_assistant`, `get_knowledge_source`, `get_ask_assistant_use_case`, `get_assistant_rate_limiter`).

## Variables de entorno

- `ASSISTANT_PROVIDER`: vacio o ausente deja el asistente no configurado. Valor valido: `claude_cli`.
- `CLAUDE_CODE_OAUTH_TOKEN`: obligatorio con `claude_cli`. Nunca se registra.
- `CLAUDE_CLI_PATH`: ejecutable del CLI (defecto `claude`).
- `ASSISTANT_TIMEOUT_SECONDS`: tiempo maximo de la llamada (defecto 45; menor que el timeout de 50 s del cliente y los 60 s del gateway).
- `ASSISTANT_MAX_OUTPUT_CHARS`: maximo de caracteres de la respuesta (defecto 8000).
- `ASSISTANT_MAX_CONCURRENCY`: tope de procesos `claude` simultaneos (defecto 4). Al agotarse, la peticion
  responde 503 sin esperar. El tope es por proceso uvicorn: el Dockerfile arranca uvicorn sin `--workers`;
  con varios workers habria que coordinarlo (otra issue). Vacio usa el defecto; no numerico, cero o
  negativo invalida la configuracion (el asistente no responde).
- `ASSISTANT_RATE_LIMIT_PER_MINUTE`: peticiones por usuario y minuto (defecto 10). Valores vacios, no
  numericos o menores que 1 usan el defecto.
- `ASSISTANT_RATE_LIMIT_PER_DAY`: peticiones por usuario y dia (defecto 100). Mismo tratamiento de valores.

## Tests

```bash
cd backend && pytest tests/assistant tests/routers/v2/test_v2_assistant.py -q
```
