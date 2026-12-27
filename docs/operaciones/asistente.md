# Asistente de ayuda: CLI, credencial y despliegue

Referencia para dejar operativo el asistente (`POST /api/v2/assistant/ask`, ADR-0013) en dev y produccion. Sin credencial el endpoint responde 503 y el resto de la aplicacion funciona igual.

## 1. El CLI en la imagen

- `backend/Dockerfile` tiene una etapa `claude-cli` (`node:22-slim`) que instala `@anthropic-ai/claude-code` en una version fijada (`ARG CLAUDE_CODE_VERSION`) y copia a la imagen final solo el binario nativo, en `/usr/local/bin/claude`. La imagen final no lleva node ni npm.
- Tamano: el binario nativo pesa unos 400 MB y es la unica opcion sin llevar node a la imagen. Es el coste fijo de tener el CLI; no se instala nada mas.
- Comprobacion: `docker compose -f docker-compose.dev.yml exec backend claude --version` debe devolver la version fijada.
- Actualizar el CLI: cambia `CLAUDE_CODE_VERSION` en el Dockerfile, reconstruye (`docker compose -f docker-compose.dev.yml build backend`) y prueba el asistente en dev antes de publicar. No uses `latest`.

### Documentos que lee el asistente (#252)

- Produccion solo lee `.md` empaquetados: `docs/dominio/*.md`, `docs/glosario.md`, `docs/planes-y-precios.md`, `docs/producto/mapa-de-pantallas.md` y `docs/producto/preguntas-frecuentes.md`. Ni codigo fuente ni datos de empresa. La lista es cerrada en `backend/src/assistant/infrastructure/markdown_knowledge.py`.
- Build: los workflows `deploy-dev.yml` y `deploy-prod.yml` ejecutan `scripts/empaquetar_conocimiento.sh`, que copia esos ficheros a `backend/knowledge/` (ignorado por git) antes de construir la imagen, porque el contexto de build es `backend/`.
- Dev: `docker-compose.dev.yml` monta `./docs` como solo lectura en `/app/knowledge`.
- Configuracion: `ASSISTANT_DOCS_DIR` cambia el directorio (defecto `/app/knowledge`). Si no existe, el asistente responde sin documentacion adicional.
- Comprobacion: `docker compose -f docker-compose.dev.yml exec backend ls /app/knowledge/dominio`.

## 2. Generar el token de suscripcion

1. En una maquina con el CLI `claude` instalado y la sesion iniciada con la cuenta de la suscripcion que pagara el consumo, ejecuta `claude setup-token`.
2. Inicia sesion en el navegador cuando lo pida. El comando imprime un token de larga duracion (`sk-ant-oat...`).
3. Copialo a Komodo (seccion 3). No lo pegues en chats, issues, PR, logs ni ficheros del repo. Si aparece en claro en algun sitio, revocalo y genera otro.

Rotar: repite `claude setup-token`, sustituye el valor en Komodo y redespliega el stack. Revocar: cierra la sesion de esa credencial desde la cuenta de la suscripcion.

## 3. Donde configurarlo

La credencial solo entra por variable de entorno del despliegue; los compose de `backend` leen el `.env` del stack (`env_file`), que Komodo genera desde las variables del stack.

| Variable | Valor | Notas |
|---|---|---|
| `ASSISTANT_PROVIDER` | `claude_cli` | Vacio o ausente: 503. |
| `CLAUDE_CODE_OAUTH_TOKEN` | token de `claude setup-token` | Secreto. Definirlo como secreto de Komodo. `.env.example` lo lista sin valor. |
| `CLAUDE_CLI_PATH` | `claude` (defecto) | Solo cambiarlo si el binario esta en otra ruta. |
| `ASSISTANT_TIMEOUT_SECONDS` | `45` (defecto) | Tiempo maximo por pregunta. |
| `ASSISTANT_MAX_OUTPUT_CHARS` | `8000` (defecto) | Recorte de la respuesta. |

Pasos: en Komodo, abre el stack del entorno (dev o produccion), anade las variables y redespliega `backend`. Para dev local, ponlas en el `.env` del worktree (no versionado).

Los logs del adaptador solo registran el codigo de salida o el timeout: nunca el token, la pregunta ni la respuesta. Para comprobar que esta definido sin imprimirlo: `grep -c '^CLAUDE_CODE_OAUTH_TOKEN=.' .env` debe dar 1.

## 4. Sin credencial

Con `ASSISTANT_PROVIDER` vacio, un valor desconocido o `CLAUDE_CODE_OAUTH_TOKEN` vacio, `POST /api/v2/assistant/ask` responde 503 ("El asistente de ayuda no esta configurado") y la aplicacion arranca con normalidad: el proveedor se construye al atender la peticion, no al arrancar. Esta cubierto por `backend/tests/assistant/test_provider.py` y `backend/tests/routers/v2/test_v2_assistant.py`.

## 5. Limites de la suscripcion

- El consumo cuenta contra los limites de uso de la suscripcion (ventana de varias horas y tope semanal), compartidos con cualquier otro uso de esa cuenta. Cuando se agotan, `claude -p` falla y el asistente responde con error hasta que se renueve la ventana.
- Cada pregunta arranca un proceso: latencia de segundos, acotada por `ASSISTANT_TIMEOUT_SECONDS`.
- El limite por usuario (#253) evita que una sola persona agote la cuota.
- Los limites exactos dependen del plan contratado y los fija Anthropic; consultalos en la cuenta antes de abrir el asistente a muchos usuarios.
- Si la suscripcion deja de permitir este uso o el volumen lo supera, la salida prevista es la API de Anthropic con API key (seccion 6).

## 6. Pasar a API key de Anthropic

No hay cambio de dominio ni de aplicacion: el asistente esta detras del puerto `AssistantPort` (ADR-0013). Queda como mejora futura (fuera de #255). Pasos previstos:

1. Crear un adaptador nuevo en `backend/src/assistant/infrastructure/` (por ejemplo `anthropic_api_assistant.py`) que implemente `AssistantPort.ask(question, role, history, context_docs)` con el SDK de Anthropic, aplicando las mismas garantias: sin herramientas, solo pregunta, rol, historial acotado y fragmentos de documentacion, y nada de datos de empresa ni el token en logs.
2. Registrarlo en `build_assistant` (`backend/src/assistant/infrastructure/provider.py`) con un valor nuevo de `ASSISTANT_PROVIDER` (por ejemplo `anthropic_api`) y leer su clave de una variable propia (por ejemplo `ANTHROPIC_API_KEY`), siempre como secreto de Komodo y listada sin valor en `.env.example`.
3. Anadir los tests del adaptador y del selector, y actualizar el ADR-0013 y este documento.
4. En Komodo, cambiar `ASSISTANT_PROVIDER`, definir la clave y redespliegar. El CLI de la imagen puede quedarse o retirarse despues.
