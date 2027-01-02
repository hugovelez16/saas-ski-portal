# Acceso: limites de entrada

Prefijo: `R-ACC`, con numeracion compartida con [acceso.md](acceso.md). Reglas
sobre lo que la API y el gateway rechazan o cortan antes o despues de ejecutar
el caso de uso. Los codigos HTTP 422 y 503 siguen
[ADR-0014](../decisiones/ADR-0014-contrato-de-errores.md); la forma de cuerpo
que fija ese ADR no esta implementada y hoy se responde con `detail`.

## Campos

| Limite | Valor | Donde se fija |
|---|---|---|
| Cuerpo de la peticion | 1 MB | `gateway/nginx.conf:client_max_body_size`, `gateway/nginx.dev.conf:client_max_body_size` |
| Errores por respuesta 422 | 50 | `backend/main.py:MAX_422_ERRORS` |
| Tamano aproximado de `input` o `ctx` | 1024 caracteres | `backend/main.py:MAX_422_VALUE_CHARS` |
| Anidamiento de `input` o `ctx` | 20 niveles | `backend/main.py:MAX_422_VALUE_DEPTH` |
| Texto de `msg` y de cada elemento de `loc` | 500 caracteres | `backend/main.py:MAX_422_TEXT_CHARS` |
| Elementos de `loc` | 20 | `backend/main.py:MAX_422_LOC_ITEMS` |
| Destinatarios en lista de una difusion | 500 | `backend/routers/v2/notification_schemas.py:RECIPIENTS_MAX` |
| Espera de un bloqueo en PostgreSQL | 5 s | `backend/database.py:LOCK_TIMEOUT_MS` |

## Reglas

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-108 | El gateway rechaza con 413 una peticion con cuerpo de mas de 1 MB | Cerrado | #725 | `gateway/nginx.conf:client_max_body_size`, `gateway/nginx.dev.conf:client_max_body_size` |
| R-ACC-109 | Una respuesta 422 de validacion lleva como maximo 50 errores | Cerrado | #725, ADR-0014 | `backend/main.py:request_validation_error_handler`, `MAX_422_ERRORS` |
| R-ACC-110 | En un error 422, `input` y `ctx` se omiten si superan unos 1024 caracteres o anidan mas de 20 niveles | Cerrado | #725, ADR-0014 | `backend/main.py:_cabe_en_json`, `_recorta_error` |
| R-ACC-111 | En un error 422, `msg` y cada texto de `loc` se truncan a 500 caracteres y `loc` a 20 elementos | Cerrado | #725, ADR-0014 | `backend/main.py:_recorta_error` |
| R-ACC-112 | Un surrogate Unicode suelto en un campo de un esquema de entrada basado en `V2Model`, incluidas claves y valores anidados, responde 422. El asistente de ayuda no usa `V2Model` y queda fuera | Cerrado | #722, ADR-0014 | `backend/routers/v2/base_schemas.py:V2Model`, `contiene_surrogate_suelto` |
| R-ACC-113 | Un surrogate suelto en `username`, `password` o `company_id` del formulario de `POST /api/v2/auth/token` responde 422 sin devolver el valor enviado | Cerrado | #722, ADR-0014 | `backend/routers/v2/base_schemas.py:rechazar_surrogates_formulario`, `backend/routers/v2/auth.py:login_for_access_token` |
| R-ACC-114 | Una respuesta 422 que refleja un surrogate suelto lo sustituye por U+FFFD, de modo que responde 422 y no 500 | Cerrado | #639, ADR-0014 | `backend/main.py:_make_json_safe` |
| R-ACC-115 | Un nombre de empresa con un surrogate suelto responde 422 en el alta y en la edicion | Cerrado | #658, ADR-0014 | `backend/routers/v2/company_fields.py:normalize_company_name` |
| R-ACC-116 | Un valor JSON anidado mas de 20 niveles (probado hasta 2000) que no cumple el esquema responde 422 sin devolver el valor ni registrarlo | Cerrado | #723, ADR-0014 | `backend/main.py:request_validation_error_handler`, `_cabe_en_json` |
| R-ACC-117 | Una peticion sin `Content-Type` JSON con un cuerpo que no es UTF-8 responde 422 sin devolver sus bytes en el error | Cerrado | #659, ADR-0014 | `backend/main.py:_encode_bytes` |
| R-ACC-118 | El registro, el alta y la edicion de usuarios y el perfil propio responden 422 si el nombre o el apellido llevan caracteres de control (categoria Unicode "Cc") | Cerrado | #585 | `backend/routers/v2/auth_schemas.py:RegisterIn`, `backend/routers/v2/user_schemas.py:_reject_control_chars_in_name`, `backend/src/shared/domain/control_chars.py:has_control_chars` |
| R-ACC-119 | El alta con Google elimina los caracteres de control del nombre y del apellido antes de guardarlos, sin rechazar la entrada | Cerrado | #585 | `backend/src/access/application/use_cases/auth/google_sign_in.py:GoogleSignInUseCase`, `backend/src/shared/domain/control_chars.py:strip_control_chars` |
| R-ACC-120 | Una difusion con mas de 500 destinatarios en lista responde 422 | Cerrado | #728, ADR-0014 | `backend/routers/v2/notification_schemas.py:BroadcastIn`, `RECIPIENTS_MAX` |
| R-ACC-121 | En la API sobre PostgreSQL, una peticion que espera un bloqueo mas de 5 s responde 503 con `Retry-After: 5`; scripts y migraciones no heredan ese limite de la aplicacion | Cerrado | #664, ADR-0014 | `backend/database.py:apply_lock_timeout`, `LOCK_TIMEOUT_MS`, `backend/main.py:operational_error_handler` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Cuerpo de 2 MB | 413 del gateway; no llega al backend | R-ACC-108 |
| Lista con 200 elementos invalidos | 422 con 50 errores | R-ACC-109 |
| Contrasena con un surrogate suelto en `POST /api/v2/auth/token` | 422 sin `input` | R-ACC-113 |
| Listas anidadas a profundidad 2000 | 422 sin `input` ni `ctx` | R-ACC-116 |
| Difusion con `recipients = "all"` a mas de 500 miembros | El tope de lista no se aplica | R-ACC-120 |
