# Contexto assistant (asistente de ayuda)

Responsabilidad: responder preguntas de ayuda sobre el funcionamiento de la aplicacion (#251). El
asistente no lee ni escribe datos de empresa ni de usuario, no ejecuta acciones y su rol efectivo sale
de BD (ADR-0013).

Estructura: `domain/` (`AssistantRole`, `ConversationTurn`, puertos, `resolve_assistant_role`,
excepciones y prompts en `prompt.py`); `application/` (`AskAssistantUseCase`); `infrastructure/`
(`ClaudeCliAssistant`, `build_assistant` en `provider.py`; `MarkdownKnowledgeSource` y
`build_knowledge_source` en `markdown_knowledge.py`).

## Reglas

- `R-ACC-02` y `R-ACC-03` (`docs/dominio/acceso.md`): la identidad y el rol de plataforma llegan de BD
  (`auth._attach_context`); el cuerpo de la peticion nunca fija el rol.
- ADR-0013 (`docs/decisiones/ADR-0013-asistente-ia.md`): rol con menor privilegio (solo `manager` y
  administrador de plataforma elevan el rol), CLI sin herramientas ni sesion, entorno minimo y pregunta
  por stdin.
- El adaptador nunca registra en logs el token, la pregunta, stdout ni stderr.

## Puertos

- Expone: `AssistantPort` (`ask(question, role, history, context_docs)`) y `KnowledgeSourcePort`
  (`find_relevant(question, role)`).
- `KnowledgeSourcePort` lo implementa `MarkdownKnowledgeSource` (#252) sobre la lista cerrada de
  `knowledge/` (`dominio/*.md` directos, `glosario.md`, `planes-y-precios.md`). Si el directorio no
  existe devuelve `[]`. Parsea una vez por proceso; `get_knowledge_source` esta cacheado.
- Excepciones: `AssistantNotConfiguredException` y `AssistantUnavailableException`, ambas heredan de
  `ServiceUnavailableException` y responden 503.

## Endpoint

- `POST /api/v2/assistant/ask` (`backend/routers/v2/assistant.py`). Cuerpo: `question` (1 a 2000
  caracteres tras recortar) e `history` (maximo 10 turnos de `user` o `assistant`, de 1 a 4000
  caracteres). Respuesta: `{"answer": "..."}`.
- Codigos: 200, 401 sin sesion, 422 por validacion, 503 si el proveedor no esta configurado o falla.
- Esquemas en `backend/routers/v2/assistant_schemas.py`. Dependencias en `backend/routers/v2/deps.py`
  (`get_assistant`, `get_knowledge_source`, `get_ask_assistant_use_case`).

## Variables de entorno

- `ASSISTANT_PROVIDER`: vacio o ausente deja el asistente no configurado. Valor valido: `claude_cli`.
- `CLAUDE_CODE_OAUTH_TOKEN`: obligatorio con `claude_cli`. Nunca se registra.
- `CLAUDE_CLI_PATH`: ejecutable del CLI (defecto `claude`).
- `ASSISTANT_TIMEOUT_SECONDS`: tiempo maximo de la llamada (defecto 60).
- `ASSISTANT_MAX_OUTPUT_CHARS`: maximo de caracteres de la respuesta (defecto 8000).

## Tests

```bash
cd backend && pytest tests/assistant tests/routers/v2/test_v2_assistant.py -q
```
