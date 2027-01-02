# Acceso: campos y casos limite

Prefijo: `R-ACC`. Complementa a [acceso.md](acceso.md), donde estan las reglas
de token, sesion, roles y alta; los limites de entrada estan en
[acceso-entrada.md](acceso-entrada.md).

## Campos

Claims del access token (JWT RS256).

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `sub` | UUID | Si | Usuario del token |
| `cid` | UUID | No | Empresa activa. Ausente si no hay ninguna (PA neutro, usuario sin empresas) |
| `scope` | texto | Si | `full`, `2fa_pending` o `impersonated` |
| `exp` | fecha | Si | Caducidad |
| `view_as` | texto | No | `worker` o `manager`, solo para PA con `cid` ("ver como" de solo lectura, R-ACC-44 a R-ACC-49). P4 lo retiraba; #440 lo mantiene |
| `admin_user_id` | UUID | No | PA que suplanta. Solo con `scope = impersonated` |
| `iat`, `type`, `jti` | varios | Si | Tecnicos: emision, tipo (`access`, `refresh`) e ID para la lista negra |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Token `2fa_pending` en `GET /users/me` | 403 | R-ACC-08 |
| Usuario desactivado con token aun vigente | 401 en la siguiente peticion | R-ACC-16 |
| Manager de A con `cid` de B pide datos de A | 403 "Cambia a esta empresa para gestionarla" | R-ACC-41 |
| Worker pide una empresa suspendida de la que es miembro | 403 "Empresa inactiva o suspendida" | R-ACC-19 |
| No miembro pide una empresa suspendida | 403 "No tienes acceso a esta empresa" | R-ACC-20 |
| PA pide una empresa inexistente | 404 | R-ACC-61 |
| PA suplantando a un worker hace `POST /work-logs` | 403 de solo lectura | R-ACC-66 |
| Manager intenta cambiar el rol de una membresia | 403 | R-ACC-64 |
| Worker de empresa gestionada intenta editar su tarifa | 403 | R-ACC-70 |
| Worker de empresa autonoma edita su tarifa | 2xx | R-ACC-71 |
| Worker, unico miembro activo de su empresa autonoma, edita los tipos de turno y pluses | 200 y evento de auditoria | R-ACC-72 |
| Worker de empresa gestionada, o de autonoma con mas de un miembro activo, edita los tipos de turno | 403 | R-ACC-72 |
| Usuario no PA crea un trabajo propio | 201: empresa autonoma, tres tipos de turno y membresia `worker`; sigue sin ser `manager` | R-EMP-06, R-ACC-76, R-ACC-77 |
| PA crea un trabajo propio | 403 | R-EMP-06, R-ACC-26 |
| Worker, unico miembro activo de su empresa autonoma activa, cambia su nombre | 200 y evento de auditoria | R-EMP-07 |
| Manager, o worker de empresa gestionada o compartida, cambia el nombre de la empresa | 403 | R-EMP-07 |
| Membresia degradada a worker | Efecto en la siguiente peticion (se invalida su cache de acceso en Redis) | R-ACC-22 |
| Unico PA activo se desactiva | 403 (a si mismo) | R-ACC-31 |
| Otro PA desactiva al unico PA activo restante | 409 | R-ACC-32 |
| PA intenta promover a un usuario a `admin` en `PUT /v2/admin/users/{id}` | 422 | R-ACC-65 |
| Login con `company_id` de una empresa sin membresia | Token con la primera empresa por `sort_order` | R-ACC-34 |
| Usuario cambia su contrasena con varias sesiones activas | Las demas sesiones quedan revocadas (`refresh` 401); la sesion actual sigue valida (sin cookie `refresh_token`, se revocan todas) | R-ACC-82 |
| Usuario restablece la contrasena por correo con varias sesiones activas | Todas las sesiones quedan revocadas (`refresh` 401); reusar el token da 400 | R-ACC-88 |
| Dos pestanas renuevan la sesion a la vez con el mismo refresh token | Las dos responden 200: una rota el token y la otra, dentro de 60 s, solo recibe un access token | R-ACC-122 |
| Refresh con el token anterior pasados 60 s de la rotacion | 401; la sesion vigente sigue activa | R-ACC-122 |
| Refresh de una sesion creada hace mas de 90 dias | 401 aunque se use a diario; hay que iniciar sesion | R-ACC-123 |
| `forgot-password` con correo existente y fallo del envio | 200 con el mismo mensaje que con correo inexistente | R-ACC-89 |
| `reset-password` con token valido de un usuario ya borrado | 400 con el mismo mensaje que un token invalido | R-ACC-88 |
| Alta publica con correo ya registrado (PA o invitacion) | 202 con mismo mensaje; no pisa la cuenta ni envia correo | R-ACC-84 |
| Cuarta alta o cuarto reenvio en una hora con el mismo correo, exista o no | 429 con `Retry-After`, mismo resultado en ambos casos | R-ACC-90 |
| Alta publica o reenvio con Redis caido | 503; no se crea nada ni se envia correo | R-ACC-91 |
| Alta con `x@sub.<dominio desechable>` o en mayusculas | 422 con mensaje generico; no se crea nada | R-ACC-92 |
| Login con usuario activo sin verificar (`email_verified_at` nulo) | 403 con mensaje propio de verificacion, sin cookies | R-ACC-83 |
| Reuso, caducidad (>24 h) o inexistencia de token en `verify-email` | 400 con el mismo mensaje generico sin distinguir | R-ACC-85 |
| Reenvio en `resend-verification` para cuenta pendiente | 202 uniforme; invalida el token anterior y emite uno nuevo | R-ACC-86 |
| PA crea o edita un turno, edita tarifa de miembro o envia difusion push en ruta operativa | 403 | R-ACC-101 |
| PA lee directamente turnos, resumen, informe, facturacion, dashboard o parte diario sin suplantacion | 403 | R-ACC-102 |
| PA inicia suplantacion sin `reason` valido o vacio | 422 | R-ACC-103 |
| Usuario de Google (`has_password = false`) llama a `POST /api/v2/me/change-password` | 400; `has_password` sigue `false` | R-ACC-104 |
| Usuario con `has_password = true` llama a `POST /api/v2/me/password-setup-email` | 400; no se envia correo | R-ACC-104 |
| Usuario con `must_change_password = true` pide `GET /api/v2/work-logs` | 403 con mensaje propio; tras cambiar la contrasena, 200 con el mismo token | R-ACC-107 |
| PA suplanta a un usuario con `must_change_password = true` y lee sus turnos | 200, en solo lectura | R-ACC-107, R-ACC-66 |
| Usuario de Google completa el enlace de `password-setup-email` | `has_password` pasa a `true`, revoca todas las sesiones activas y permite login con correo y contrasena | R-ACC-104 |
