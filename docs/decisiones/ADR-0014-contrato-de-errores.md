# ADR-0014: Contrato de errores entre backend, gateway y frontend

Estado: Aceptada (2026-12-10). Implementacion pendiente en las issues listadas
al final (#364 deja solo el diseno).

Los limites de entrada vigentes que responden 413, 422 o 503 estan en
[../dominio/acceso-entrada.md](../dominio/acceso-entrada.md).

## Contexto

Hoy no hay un contrato de error comun. Cada capa produce y consume errores a su
manera:

- **Backend.** `domain_exception_handler` (`backend/main.py`) devuelve
  `{"detail": exc.message}` con el texto que puso quien lanzo la excepcion;
  `request_validation_error_handler` devuelve `exc.errors()` de Pydantic tal
  cual (`loc`, `msg` en ingles e `input`, el valor enviado). Los handlers de
  `MissingWorklogUnitError` y `MissingWorklogDatesError` devuelven `str(exc)`.
  `require_module` (`backend/routers/deps.py`) incluye el nombre interno del
  modulo (`push_notifications`) y `require_active_member` revela la estructura
  de membresias. El 500 generico (`backend/request_id.py`) responde
  `"Internal Server Error"` en ingles. Hay `str(exc)` en invitaciones,
  dashboard y `work_logs.py`, y `compute_updated_values.py` incluye el nombre
  del miembro en el mensaje.
- **Gateway.** `gateway/nginx.conf` y `gateway/nginx.dev.conf` no tienen
  `error_page`: los 429 de `limit_req` (ADR-0011) y los 502 y 504 salen con la
  pagina HTML por defecto de Nginx, sin JSON y sin `request_id`.
- **Frontend.** El interceptor de `frontend/src/lib/api.ts` convierte `loc` y
  `msg` en la descripcion del toast (`name: Field required; rate: Input should
  be a valid number`) y el test `api.interceptor.test.ts` lo fija a proposito.
  `describeLoadError` pinta el `detail`. La empresa suspendida se detecta
  comparando el texto literal `Empresa inactiva o suspendida`. 400 y 429 no
  tienen titulo en `titleForStatus` y por eso no notifican. Hay dos librerias
  de toast en paralelo: el `Toaster` de shadcn (`useToast`, unos 55 ficheros)
  y `sonner` (6 ficheros de codigo: guards de `/manager` y del parte diario,
  `admin/modules` y `company-dashboard`). Varios dialogos y las pantallas de
  reset, forgot, force-change-password y profile pasan el `detail` del backend
  directamente al usuario. Hay toasts en ingles (`Profile updated`, `Email
  Sent`, `2FA reset`).

Consecuencias de no tener contrato: el usuario basico ve nombres de campos y
modulos y mensajes en ingles, el frontend depende del texto exacto del backend
y cualquier cambio de redaccion rompe comportamiento.

## Decision

### 1. Forma del cuerpo

Toda respuesta de error de `/api/` (backend y gateway) tiene esta forma:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Revisa los datos marcados.",
    "fields": [
      {"field": "rate", "code": "INVALID_NUMBER", "message": "Introduce un numero valido."}
    ],
    "request_id": "6f1c..."
  }
}
```

- `code`: obligatorio. Cadena en mayusculas del catalogo (apartado 2). Es lo
  unico que el frontend usa para decidir comportamiento. Codigos estables: un
  codigo publicado no cambia de significado; si hace falta otro, se anade.
- `message`: obligatorio. Texto en espanol, apto para el usuario basico
  (apartado 4). Sirve de respaldo cuando el frontend no tiene texto propio
  para el `code`; nunca se compara.
- `fields`: opcional, solo en `VALIDATION_ERROR` y en errores de negocio
  asociados a un campo. `field` es el nombre del campo del formulario segun el
  esquema publico (sin prefijos `body` o `query`, con `.` para anidados);
  `code` es un subcodigo (`REQUIRED`, `INVALID_NUMBER`, `INVALID_EMAIL`,
  `TOO_LONG`, `TOO_SHORT`, `OUT_OF_RANGE`, `INVALID_FORMAT`, `INVALID_CHOICE`,
  `DUPLICATE`); `message` es el texto en espanol para pintar junto al campo.
  Nunca incluye el valor enviado (`input`).
- `request_id`: obligatorio en todas las respuestas, igual que la cabecera
  `X-Request-ID`. En los errores generados por Nginx es `$request_id`.
- Datos extra de un codigo concreto van en una clave propia dentro de `error`
  y solo si el catalogo la define (hoy `plan_limit` en
  `PLAN_LIMIT_CONFIRMATION_REQUIRED` y `PLAN_HARD_LIMIT`, y `retry_after` en
  `RATE_LIMITED`).

Se envuelve en `error` (y no se deja `detail` en la raiz) para distinguir sin
ambiguedad el cuerpo nuevo del de FastAPI durante la transicion
(apartado 7) y porque `detail` ya tiene dos formas incompatibles (cadena y
lista).

### 2. Catalogo inicial

| `code` | Estado | `message` por defecto |
|---|---|---|
| `BAD_REQUEST` | 400 | No se ha podido procesar la peticion. Revisa los datos e intentalo de nuevo. |
| `VALIDATION_ERROR` | 422 | Revisa los datos marcados. |
| `INVALID_CREDENTIALS` | 401 | Correo o contrasena incorrectos. |
| `SESSION_EXPIRED` | 401 | Tu sesion ha caducado. Inicia sesion de nuevo. |
| `FORBIDDEN` | 403 | No tienes permiso para realizar esta accion. |
| `FEATURE_UNAVAILABLE` | 403 | Esta funcion no esta disponible en tu cuenta. Contacta con el responsable de tu empresa. |
| `COMPANY_SUSPENDED` | 403 | Tu empresa esta suspendida. Contacta con el administrador. |
| `NOT_FOUND` | 404 | No hemos encontrado lo que buscas. |
| `CONFLICT` | 409 | La operacion choca con datos existentes. Recarga e intentalo de nuevo. |
| `PLAN_LIMIT_CONFIRMATION_REQUIRED` | 409 | Esta operacion supera lo incluido en tu plan y tiene un coste adicional. |
| `PLAN_HARD_LIMIT` | 409 | Tu plan no admite mas usuarios de este tipo. |
| `RATE_LIMITED` | 429 | Demasiados intentos. Espera un momento e intentalo de nuevo. |
| `EMAIL_DELIVERY_FAILED` | 502 | No hemos podido enviar el correo. Intentalo de nuevo mas tarde. |
| `SERVICE_UNAVAILABLE` | 503 | El servicio no esta disponible en este momento. Intentalo de nuevo en unos minutos. |
| `UPSTREAM_UNAVAILABLE` | 502 | No se ha podido conectar con el servidor. Intentalo de nuevo en unos minutos. |
| `UPSTREAM_TIMEOUT` | 504 | El servidor ha tardado demasiado en responder. Intentalo de nuevo. |
| `INTERNAL_ERROR` | 500 | Ha ocurrido un error inesperado. Intentalo de nuevo. |

Notas:

- `EMAIL_DELIVERY_FAILED` pasa de 500 a 502: el fallo es de un servicio
  externo, no del backend. Si el cambio de estado rompe algun cliente, la
  issue de backend puede mantener 500 con el mismo `code`; lo que manda es el
  `code`.
- Los codigos de negocio mas finos (por ejemplo `WORK_LOG_OVERLAP`,
  `INVITATION_EXPIRED`, `INVALID_2FA_CODE`) se anaden al catalogo en las
  issues que los necesiten, con su estado y su `message`. El catalogo vive en
  codigo en un solo sitio por capa (apartado 8) y este ADR solo fija los
  iniciales.
- `plan_limit_confirmation_required` y `plan_hard_limit`
  (`backend/src/membership/application/use_cases/plan_limits.py`) pasan a
  `PLAN_LIMIT_CONFIRMATION_REQUIRED` y `PLAN_HARD_LIMIT` en `error.code`. El
  payload actual (`OverLimitInfo.to_dict()`) va en `error.plan_limit` sin
  cambios, incluido su campo `code` en minusculas, que se mantiene mientras
  exista `plan_limit` en la raiz (apartado 7). El frontend decide por
  `error.code`; `getPlanLimitFromError` (`frontend/src/lib/api.ts`) deja de
  leer `plan_limit.code` en la issue de frontend.

### 3. Tratamiento por estado

| Estado | Backend | Frontend |
|---|---|---|
| 400 | `BAD_REQUEST` o un codigo de negocio. | Toast con titulo "No se ha podido completar" y el texto del `code`. |
| 401 | `INVALID_CREDENTIALS` en login y 2FA; `SESSION_EXPIRED` en el resto. | Como hoy: un intento de refresh y repeticion. Si el refresh falla con 401 o 403, sesion caducada sin toast. Si falla por red o 5xx, no se cierra la sesion: toast de conexion y la peticion se rechaza (apartado 9). En login, error en el formulario, sin toast. |
| 403 | `FORBIDDEN`, `FEATURE_UNAVAILABLE` o `COMPANY_SUSPENDED`. | `COMPANY_SUSPENDED`: pantalla o aviso de empresa suspendida (sustituye a la comparacion de texto). `FEATURE_UNAVAILABLE`: aviso con el nombre comercial del modulo si el frontend lo conoce. `FORBIDDEN`: toast "Sin permiso" o redireccion con `NO_ACCESS_MESSAGE` en los guards. |
| 404 | `NOT_FOUND`. | En cargas de pagina, pantalla `not-found.tsx`; en acciones, toast "No encontrado". |
| 409 | `CONFLICT`, `PLAN_LIMIT_CONFIRMATION_REQUIRED`, `PLAN_HARD_LIMIT` o un codigo de negocio. | `PLAN_LIMIT_CONFIRMATION_REQUIRED` no notifica (dialogo `PlanLimitWarning`, como hoy). El resto, toast "Conflicto". |
| 422 | `VALIDATION_ERROR` con `fields`. | Si el formulario tiene el campo, error junto al campo con `fields[].message`; si no, toast "Datos no validos" con `error.message`. Nunca se pintan nombres de campo en el toast. |
| 429 | `RATE_LIMITED` con `retry_after` y cabecera `Retry-After` (backend y gateway). | Toast "Demasiados intentos" con el texto del `code`; sin reintento automatico. |
| 5xx | `INTERNAL_ERROR`, `SERVICE_UNAVAILABLE`, `EMAIL_DELIVERY_FAILED`, `UPSTREAM_UNAVAILABLE` o `UPSTREAM_TIMEOUT`. | Toast "Error del servidor" con el texto del `code` y "Enviar a soporte" con `request_id` (como hoy). |
| Red | Sin respuesta. | Toast "Error de conexion" (como hoy) con "Enviar a soporte". |
| Timeout del cliente | Sin respuesta (`ECONNABORTED`). | Toast "El servidor no responde" con el texto de `UPSTREAM_TIMEOUT`. |
| Cancelada | Sin respuesta. | Sin toast (como hoy). |

Aislamiento multiempresa (ADR-0004): una empresa o recurso inexistente, ajeno
o sin membresia responde igual, con el mismo estado y el mismo `code`, sin
`fields` ni datos que permitan distinguirlos. Donde ADR-0004 fija 403, el cuerpo
es `FORBIDDEN` con su `message` por defecto; donde un endpoint responde 404
para un recurso de otra empresa, es `NOT_FOUND` con su `message` por defecto
igual que para uno inexistente. Solo el PA recibe el 404 de empresa
inexistente. `COMPANY_SUSPENDED` se emite solo despues de comprobar la
membresia, como hoy.

### 4. Que ve cada rol

Regla general: el usuario basico (worker) nunca ve nombres de modulos, campos
internos, roles, ids, trazas, SQL ni codigos HTTP. El manager y el admin de
empresa, y el PA, pueden recibir detalle accionable (que modulo falta, que
limite del plan se supera), pero nunca SQL, trazas, ids internos ni nombres de
tablas o clases.

El backend compone `message` segun el rol del actor solo cuando el detalle es
accionable para ese rol; si no, usa el `message` por defecto del catalogo. El
`code` no cambia con el rol.

Ejemplos:

- **Acceso a un modulo no activo** (`FEATURE_UNAVAILABLE`, 403).
  - Worker: "Esta funcion no esta disponible en tu cuenta. Contacta con el
    responsable de tu empresa."
  - Manager o admin de empresa: "Tu empresa no tiene activo el modulo
    Notificaciones push. Puedes activarlo desde Modulos." (nombre comercial
    del modulo, nunca el `code_name` `push_notifications`).
- **Validacion de un turno** (`VALIDATION_ERROR`, 422). Igual para todos los
  roles: `message` "Revisa los datos marcados." y `fields` con
  `{"field": "rate", "code": "INVALID_NUMBER", "message": "Introduce un numero
  valido."}`. El toast no lista campos; el formulario los marca.
- **Limite del plan** (`PLAN_LIMIT_CONFIRMATION_REQUIRED`, 409). Solo lo
  reciben quienes pueden invitar (manager y admin), con `plan_limit` completo
  para el dialogo de confirmacion.
- **Error interno** (`INTERNAL_ERROR`, 500). Igual para todos: `message` por
  defecto y `request_id`. El PA consulta la causa en los logs con el
  `request_id`.

### 5. Que va solo a logs

Nunca sale en el cuerpo ni en el toast, y se registra en el log del backend con
el `request_id`:

- Trazas, `str(exc)` de excepciones no previstas, SQL y errores del driver.
- El `input` de Pydantic y cualquier valor enviado por el cliente.
- Nombres internos: `code_name` de modulos, clases, tablas, claves de tipo de
  turno, nombres de endpoints de terceros.
- Ids internos y datos personales de terceros (por ejemplo el nombre de otro
  miembro en `compute_updated_values.py`).
- El motivo real de un 403 o 404 de aislamiento (inexistente, ajeno o sin
  membresia).
- La respuesta de proveedores externos (correo, push).

El log no registra contrasenas, tokens ni el cuerpo completo de la peticion.

### 6. Gateway: 429, 502 y 504

En `gateway/nginx.conf` y `gateway/nginx.dev.conf`, la `location /api/` (y la
de `calendar-feed`) declara `error_page` hacia locations internas que devuelven
el contrato:

```nginx
error_page 429 = @api_rate_limited;
error_page 502 503 = @api_upstream_unavailable;
error_page 504 = @api_upstream_timeout;

location @api_rate_limited {
    default_type application/json;
    add_header Retry-After 1 always;
    add_header X-Request-ID $request_id always;
    return 429 '{"error":{"code":"RATE_LIMITED","message":"Demasiados intentos. Espera un momento e intentalo de nuevo.","request_id":"$request_id"}}';
}
```

Y lo mismo para 502 (`UPSTREAM_UNAVAILABLE`) y 504 (`UPSTREAM_TIMEOUT`). Las
locations internas repiten el bloque de cabeceras de seguridad (regla ya
escrita en el propio `nginx.conf`: si una location define `add_header`, repite
todas). `proxy_intercept_errors` queda desactivado: los errores que genera el
backend pasan tal cual, porque ya cumplen el contrato. El `request_id` de
Nginx se propaga al backend con `proxy_set_header X-Request-ID $request_id`
para que el log del gateway y el del backend compartan id; la issue de gateway
comprueba que el middleware de `backend/request_id.py` lo acepta.

### 7. Compatibilidad transitoria

Durante la migracion el backend responde con las dos formas a la vez:

```json
{"error": {"code": "...", "message": "...", "request_id": "..."}, "detail": "<message>"}
```

- `detail` es siempre una cadena igual a `error.message` (nunca la lista de
  Pydantic). Se mantiene solo para el codigo del frontend que aun lea
  `detail`.
- El frontend lee primero `error`; si no existe (respuesta antigua o de un
  proxy ajeno), usa el texto generico de su estado, nunca `detail` crudo.
- Cuando ningun fichero de `frontend/src` lea `response.data.detail` (se
  comprueba con grep en la issue de cierre), el backend deja de enviar
  `detail` y se anota en el CHANGELOG como cambio incompatible de la API.
- `plan_limit` sigue tambien en la raiz durante la transicion, con el mismo
  contenido que `error.plan_limit`.

### 8. Frontend: una libreria de toast y composicion por `code`

- **Una sola libreria: el toast de shadcn** (`@/components/ui/toaster`,
  `useToast`). Es la que usa el notifier global y la mayoria del codigo (unos
  55 ficheros frente a 6 de `sonner`). Los usos de `sonner` pasan a `useToast`
  y se retira `SonnerToaster` de `providers.tsx` y la dependencia.
- El catalogo del frontend vive en un solo modulo (por ejemplo
  `frontend/src/lib/api-errors.ts`) con, por `code`, el titulo y el texto en
  espanol. Una funcion `describeApiError(error)` devuelve `{code, title,
  description, fields}`:
  1. `title`: el del `code` en el catalogo; si no esta, el del estado; si no,
     "Error".
  2. `description`: el texto del catalogo para el `code`; si no esta,
     `error.message` del backend; si no hay cuerpo del contrato, el texto
     generico del estado.
  3. `fields`: `error.fields` tal cual, para el formulario.
- Las pantallas pueden sustituir el texto de un `code` por uno contextual
  ("No se ha podido guardar el turno"), pero deciden siempre por `code`,
  nunca por el texto. Desaparecen `formatErrorDetail`, la comparacion con
  `SUSPENDED_COMPANY_DETAIL` y el paso directo de `detail` en dialogos y
  pantallas.
- `meta.silent` se usa solo cuando la pantalla muestra el error por su cuenta
  (formulario con `fields`, pantalla de error, dialogo de limite de plan). Una
  peticion silenciosa debe tratar el error en el mismo componente; no se usa
  para ocultar errores.
- Los toasts de exito y de error escritos a mano pasan a espanol.

### 9. Huecos a cubrir

Las issues de implementacion cierran estos huecos detectados:

- 400, 429 y cualquier estado sin titulo en `titleForStatus` hoy no notifican:
  pasan a tener titulo y texto por `code`.
- `meta.silent`: inventariar sus usos y dejar solo los que cumplen el
  apartado 8.
- Refresh con fallo de red o 5xx: hoy rechaza la peticion original sin
  avisar; pasa a toast de conexion o de servidor sin cerrar la sesion.
- No existe `frontend/src/**/not-found.tsx`: se crea al menos
  `frontend/src/app/not-found.tsx` para los 404 de pagina.
- `frontend/src/infrastructure/http/HttpClient.ts` no se importa en ningun
  sitio: se elimina en la issue de frontend en lugar de adaptarlo al contrato.
- El reporte de soporte (`app/(app)/error.tsx`, `global-error.tsx`) recibe
  `error.message`: pasa a enviar `code` y `request_id`, no el texto.
- El aislamiento 404 frente a 403 solo se ha comprobado en
  `access_policy.py` y en `work_logs.py`: la issue de backend revisa el resto
  de endpoints contra el apartado 3.

## Consecuencias

- El frontend deja de depender del texto del backend: cambiar un `message` no
  rompe comportamiento.
- El usuario basico deja de ver nombres de campos, modulos y mensajes en
  ingles; el detalle real queda en los logs con `request_id`.
- Durante la transicion el cuerpo lleva `error` y `detail`, con algo de
  redundancia; se retira `detail` en un cambio incompatible anotado.
- Cada codigo nuevo exige tocar dos catalogos (backend y frontend). Un test en
  cada capa comprueba que todo `code` emitido o consumido esta en su catalogo.
- El test `api.interceptor.test.ts` que fija el `detail` crudo en ingles se
  reescribe en la issue de frontend.
- Fuera de este ADR: politica de retencion y visibilidad del reporte de
  soporte, y el modelo de permisos y modulos.

## Issues de implementacion propuestas

Se crean en Backlog despues de fusionar este ADR. Orden: 1 antes que 3 y 4; 2
en paralelo con 1; 5 al final.

1. **Backend: cuerpo de error y catalogo** (`area/backend`).
   Ficheros probables: `backend/main.py`, `backend/request_id.py`,
   `backend/src/shared/domain/domain_exceptions.py` (anadir `code` a
   `DomainException`), un modulo nuevo de catalogo en
   `backend/src/shared/`, `backend/routers/deps.py`, `backend/access_policy.py`,
   `backend/src/membership/application/use_cases/plan_limits.py`, tests en
   `backend/tests/`. Alcance: handlers con el contrato y `detail` transitorio,
   422 sin `input`, `fields` con subcodigos, 500 en espanol, codigos de plan,
   `FEATURE_UNAVAILABLE` por rol, `COMPANY_SUSPENDED`.
2. **Gateway: JSON en 429, 502 y 504** (`area/infra`).
   Ficheros probables: `gateway/nginx.conf`, `gateway/nginx.dev.conf`,
   `docs/operaciones/gateway-ip-real.md`. Alcance: apartado 6 y propagacion de
   `X-Request-ID`.
3. **Backend: mensajes y aislamiento por endpoint** (`area/backend`).
   Ficheros probables: `backend/routers/v2/dashboard.py`,
   `backend/routers/v2/invitations.py`, `backend/routers/v2/admin/invitations.py`,
   `work_logs.py`, `compute_updated_values.py`, handlers de
   `MissingWorklogUnitError` y `MissingWorklogDatesError`. Alcance: quitar
   `str(exc)` y textos en ingles, codigos de negocio nuevos, revision 404/403
   del apartado 3.
4. **Frontend: interceptor, catalogo y una sola libreria de toast**
   (`area/frontend`). Ficheros probables: `frontend/src/lib/api.ts`,
   `frontend/src/lib/api-errors.ts` (nuevo), los 6 ficheros de codigo con
   `sonner` (`frontend/src/components/providers.tsx`,
   `frontend/src/app/(app)/manager/layout.tsx`,
   `frontend/src/app/(app)/daily-report/page.tsx`,
   `frontend/src/app/(app)/admin/modules/page.tsx`,
   `frontend/src/app/(app)/admin/modules/[moduleId]/page.tsx`,
   `frontend/src/components/manager/company-dashboard.tsx`) y los 2 tests que
   lo mockean (`frontend/src/__tests__/app/manager-layout.test.tsx`,
   `frontend/src/__tests__/app/daily-report-page.test.tsx`),
   `frontend/src/app/not-found.tsx` (nuevo),
   `frontend/src/infrastructure/http/HttpClient.ts` (borrar),
   `frontend/src/__tests__/lib/api.interceptor.test.ts`. Alcance:
   apartados 8 y 9 salvo los textos de cada pantalla.
5. **Frontend: textos y formularios por `code`** (`area/frontend`).
   Ficheros probables: `user-dialog.tsx`, `manager-add-log-dialog.tsx`,
   `admin-dialog.tsx`, `details-dialog.tsx`, pantallas de reset, forgot,
   force-change-password y profile, `app/(app)/error.tsx`,
   `global-error.tsx`. Alcance: quitar el paso de `detail`, `fields` en los
   formularios, toasts en espanol y reporte de soporte con `code`. Al terminar,
   grep sin lecturas de `response.data.detail` y issue para retirar `detail`
   del backend.
