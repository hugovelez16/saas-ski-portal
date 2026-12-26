# Acceso

Prefijo: `R-ACC`. Tablas: `users`, `company_members`, `user_sessions`. Modelos:
`User`, `CompanyMember`, `UserSession` (`backend/models.py`). Politica:
`backend/access_policy.py`; dependencias: `backend/routers/deps.py`.

Reglas de token, sesion, [empresa activa](../glosario.md), roles,
[suplantacion](../glosario.md) y que ve cada rol. "Ver como" se retira
(2026-11-22, P4 de [revision-base.md](../producto/revision-base.md)).

Las reglas R-ACC-64 a R-ACC-79 (R-ACC-79 retirada el 2026-12-11, #397) y los cambios de R-ACC-27, R-ACC-44 a 49 y
R-ACC-53 vienen de las decisiones de la revision de base (#114, 2026-11-22).
Describen el comportamiento objetivo: el codigo aun no las cumple.
Sustituye a las secciones 2.2, 3 y 9 de
`logica-negocio-empresa.md` (eliminado, ver historial de git). En la columna Codigo, "objetivo" significa que la regla no esta
implementada hoy; las citas se comprobaron con `grep` el 2026-11-21.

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

## Reglas

### Token y sesion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-01 | El access token se firma con RS256 y caduca a los 30 min | Cerrado | 3.1 | `backend/auth.py:create_access_token` |
| R-ACC-02 | El access token no lleva `role` ni `is_admin`; solo los claims de la tabla Campos | Cerrado | 3.1, O7 | `backend/auth.py:generate_user_tokens` |
| R-ACC-03 | El rol de plataforma se lee de BD en cada peticion y el de empresa desde BD con cache Redis de 60 s (R-ACC-21); si el token trae `role` o `is_admin`, se ignoran | Cerrado | 3.1, O7, #397 | `backend/auth.py:_attach_context`, `backend/routers/deps.py:load_company_facts` |
| R-ACC-04 | El frontend obtiene rol de plataforma, empresa activa y rol activo de `GET /api/v2/me` (en "ver como", `active_role` es el rol elegido y `view_as` va informado) | Cerrado | 3.1 | `backend/routers/v2/me.py:read_me`, `backend/src/access/application/use_cases/user/get_my_profile.py:GetMyProfileUseCase`, `backend/src/membership/application/use_cases/get_user_membership_flags.py:GetUserMembershipFlagsUseCase` |
| R-ACC-05 | El token se lee de la cookie HttpOnly `access_token` o, si falta, de la cabecera `Authorization: Bearer` | Cerrado | FRD 2.1 (eliminado, ver historial de git), Repaso 2026-11-25 | `backend/auth.py:get_token_from_request` |
| R-ACC-06 | El `scope` no es un plan ni un permiso de empresa: el usuario gratuito tiene su empresa autonoma y sus turnos propios, sin modulos de pago; los modulos se contratan despues como suscripcion de su empresa (`module_subscriptions`). El cobro a particulares (B2C) queda aplazado (O16) | Cerrado | 3.1, O16, Repaso 2026-11-25 | objetivo (no hay cuenta gratuita) |
| R-ACC-07 | Login con contrasena correcta y 2FA activo emite un token `2fa_pending` de 5 min y ningun refresh token | Cerrado | 3.1, FRD RF-03 (eliminado, ver historial de git) | `backend/routers/v2/auth.py:login_for_access_token`, `backend/src/access/application/use_cases/auth/issue_session.py:IssueAuthSessionUseCase` |
| R-ACC-08 | Un token `2fa_pending` solo vale en `POST /verify-2fa`; en cualquier otro endpoint responde 403 | Cerrado | 3.2 n.3 | `backend/auth.py:get_verified_user`, `backend/routers/v2/auth.py:verify_2fa`, `backend/src/access/application/use_cases/auth/verify_two_factor.py:VerifyTwoFactorUseCase` |
| R-ACC-09 | `POST /verify-2fa` con un token que no es `2fa_pending` responde 403 | Cerrado | 3.2 n.3 | `backend/routers/v2/auth.py:verify_2fa`, `backend/src/access/application/use_cases/auth/verify_two_factor.py:VerifyTwoFactorUseCase` |
| R-ACC-10 | Login de un usuario con `users.is_active = false` responde 403 (tambien si es PA) y el frontend muestra "Tu cuenta ha sido suspendida. Contacta con soporte". Desactivar un usuario (solo PA, cierra toda la plataforma) es distinto de desactivar una membresia (cierra una empresa) | Cerrado | 2.3, 3.4, Repaso 2026-11-25 (ronda 2 7.3) | `backend/src/access/application/use_cases/auth/issue_session.py:IssueAuthSessionUseCase`; mensaje especifico en `frontend/src/app/(auth)/login/page.tsx`: objetivo |
| R-ACC-11 | El alta publica con correo y contrasena vive en `POST /api/v2/auth/register` (R-ACC-75 a R-ACC-77, R-ACC-83 a R-ACC-86); el PA sigue pudiendo crear usuarios desde `POST /api/v2/admin/users` (ya verificados) | Cerrado | 3.4, P1, #200 | `backend/routers/v2/auth.py:register`, `backend/src/access/application/use_cases/auth/register_user.py:RegisterUserUseCase`, `backend/src/access/application/use_cases/user/create_user.py:CreateUserUseCase` |
| R-ACC-12 | El bypass de login de desarrollo solo funciona con `ENVIRONMENT=development` y `DEV_LOGIN_BYPASS` activos | Cerrado | 3.4 (P-9) | `backend/dev_seed.py:is_dev_mode` |
| R-ACC-13 | Si `DEV_LOGIN_BYPASS` esta activo fuera de `ENVIRONMENT=development`, el arranque se aborta | Cerrado | 3.4 (P-9) | `backend/dev_seed.py:assert_dev_bypass_safe` |
| R-ACC-14 | El seed inicial solo crea PA y empresa si no existe ningun PA | Cerrado | 3.4 | `backend/seed.py:seed_initial_data` |
| R-ACC-82 | Al cambiar la contrasena propia (`POST /api/v2/me/change-password`, solo cuando `users.has_password = true`; con `has_password = false` responde 400, ver R-ACC-104), se revocan en la misma transaccion el resto de sesiones activas del usuario (`user_sessions.is_active = false`, `revoked_at` relleno); la sesion actual (identificada por el hash SHA-256 de la cookie `refresh_token`) sigue valida, y si la peticion no trae cookie `refresh_token` se revocan todas las sesiones activas | Cerrado | #214, #401 | `backend/routers/v2/me.py:change_my_password`, `backend/src/access/application/use_cases/user/change_my_password.py:ChangeMyPasswordUseCase`, `backend/src/access/infrastructure/user_repository.py:SqlAlchemyUserRepository.set_password` |
| R-ACC-88 | Al restablecer la contrasena por correo (`POST /api/v2/auth/reset-password`), se revocan en la misma transaccion que el cambio de hash todas las sesiones activas del usuario, sin excepcion de sesion actual (quien restablece no tiene sesion). El token de reset (`type=reset`, 30 min) es de un solo uso: se reclama de forma atomica en Redis (`SET NX`) antes de cambiar la contrasena; si ya se uso, no es valido, su usuario ya no existe o Redis no esta disponible, responde 400 con el mismo mensaje y no cambia nada | Cerrado | #224, #240 | `backend/src/access/application/use_cases/auth/confirm_password_reset.py:ConfirmPasswordResetUseCase`, `backend/auth.py:consume_reset_token`, `SqlAlchemyUserRepository.set_password` |
| R-ACC-89 | `POST /api/v2/auth/forgot-password` responde siempre 200 con el mismo mensaje, exista o no el correo y aunque falle el envio. El correo se envia en segundo plano despues de responder (`BackgroundTasks`), para no revelar por tiempo de respuesta que correos existen; si el envio falla, solo se registra en el log el id del usuario (sin correo ni token). `POST /api/v2/auth/token` verifica la contrasena contra un hash ficticio cuando el usuario no existe o no tiene contrasena, para no revelar por tiempo de respuesta que correos existen | Cerrado | #224, #240 | `backend/routers/v2/auth.py:forgot_password`, `backend/src/access/application/use_cases/auth/request_password_reset.py:RequestPasswordResetUseCase`, `backend/src/access/application/use_cases/auth/login.py:LoginUseCase` |
| R-ACC-104 | `users.has_password` (expuesto en `GET /api/v2/me`) distingue si el usuario tiene contrasena propia (`false` en los usuarios nuevos creados con Google; la migracion deja `has_password = true` por defecto en todos los usuarios existentes sin relleno retroactivo). Un usuario con `has_password = false` no puede fijar clave directa por `POST /api/v2/me/change-password` (400): debe confirmar por correo mediante `POST /api/v2/me/password-setup-email` (400 si `has_password = true`, 403 en suplantacion y "ver como", limite de 3/h por correo en Redis con cierre en 503 y `auth_zone` en el gateway), que envia un enlace de un solo uso de 30 min hacia `/reset-password` y `POST /api/v2/auth/reset-password` (R-ACC-88); al completarlo pasa `has_password = true` y revoca todas las sesiones activas | Cerrado | #401 | `backend/models.py:User`, `backend/routers/v2/me.py:request_password_setup_email`, `backend/src/access/application/use_cases/user/request_first_password_setup.py:RequestFirstPasswordSetupUseCase`, `backend/src/access/application/use_cases/user/change_my_password.py:ChangeMyPasswordUseCase`, `backend/src/access/application/use_cases/auth/google_sign_in.py:GoogleSignInUseCase`, `frontend/src/app/(app)/profile/page.tsx` |

### Comprobaciones en cada peticion

Orden unico; un fallo corta la peticion. R-ACC-18 a R-ACC-23 se aplican en los
endpoints de una empresa, a traves de `deps.authorize`.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-15 | Sin token, o con token mal firmado, caducado o en la lista negra (`jti`), responde 401 | Cerrado | 3.2 n.1 | `backend/auth.py:get_verified_user`. Hallazgo #78: acepta refresh tokens |
| R-ACC-16 | Si el usuario del token no existe o tiene `users.is_active = false`, responde 401 | Cerrado | 3.2 n.2 | `backend/auth.py:get_verified_user` |
| R-ACC-17 | Solo los scopes `full` e `impersonated` acceden a endpoints normales | Cerrado | 3.2 n.3 | `backend/auth.py:get_verified_user` rechaza `2fa_pending`; un scope desconocido no se rechaza (solo los emite el backend) |
| R-ACC-18 | Quien no es PA y no tiene membresia activa en la empresa recibe 403 | Cerrado | 3.2 n.5 | `backend/access_policy.py:authorize_company`, `backend/src/membership/infrastructure/company_member_repository.py:SqlAlchemyCompanyMemberRepository` |
| R-ACC-19 | Quien no es PA y opera sobre una empresa suspendida recibe 403 | Cerrado | 3.2 n.4, 4.5 | `backend/access_policy.py:authorize_company` |
| R-ACC-20 | La membresia se comprueba antes que la suspension: un no miembro recibe el mismo 403 tanto si la empresa esta suspendida como si no | Cerrado | 9 (P-5) | `backend/access_policy.py:authorize_company` |
| R-ACC-21 | Los hechos de acceso usuario x empresa (`company_active`, `is_managed`, `membership_active`, `membership_role`) se guardan en Redis con TTL de 60 s (clave `access:<user>:<company>`) antes de consultar BD para evitar una consulta por peticion; si Redis falla o no tiene el dato, se lee de BD y la peticion sigue. No se cachean empresas inexistentes | Cerrado | 3.2 n.6, #397 | `backend/routers/deps.py:load_company_facts` (`SqlAlchemyCompanyMemberRepository`), `backend/access_cache.py` |
| R-ACC-22 | Cambiar o borrar una empresa o una membresia (rol o estado) invalida su cache de acceso en Redis al momento (`invalidate_company` o `invalidate_membership`), para que el cambio surta efecto en la siguiente peticion | Cerrado | 3.2, #397 | `backend/src/membership/infrastructure/company_member_repository.py:SqlAlchemyCompanyMemberRepository` (`save`, `delete`) y `backend/src/company/infrastructure/company_repository.py:SqlAlchemyCompanyRepository` (`save`, `delete`), `backend/access_cache.py` |
| R-ACC-23 | Si el rol no alcanza el minimo del endpoint, responde 403 | Cerrado | 3.2 n.7 | `backend/access_policy.py:authorize_company` |
| R-ACC-24 | En un endpoint de pago sin el modulo suscrito por la empresa responde 403; el PA actuando pasa. Solo hay suscripciones de empresa (P10) | Cerrado | 3.2 n.8, P10 | `backend/routers/deps.py:require_module`, `backend/routers/deps.py:authorize`; hoy cuenta tambien el modulo del usuario: objetivo |
| R-ACC-25 | La API de administracion del PA vive separada bajo `/api/v2/admin/...`, con la comprobacion de PA una sola vez en la entrada del router; las rutas normales no tienen excepciones de PA ni repiten `if not is_platform_admin`. Se aplica contexto a contexto junto con la migracion a v2 | Cerrado | P2, Repaso 2026-11-25 (D1) | `backend/routers/v2/admin/` (`dependencies=[Depends(deps.require_platform_admin)]` en cada router, p. ej. `audit_logs.py`); objetivo en el resto (hoy `access_policy.py` y 4 handlers repiten la comprobacion de PA) |
| R-ACC-79 | **Retirada (2026-12-11, #397); siguen vigentes R-ACC-21 y R-ACC-22.** Proponia leer rol y estado de la membresia de BD en cada peticion sin cache (P11); descartada/aplazada por decision del responsable | Retirada | P11, #397 | no aplica (P11 descartada/aplazada; sigue activa la cache en `backend/access_cache.py`) |

### Roles

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-26 | El PA es el usuario con `users.role = admin`. No puede tener membresias ni empresa activa: el seed deja de hacerlo manager de la empresa inicial y anadir un PA como miembro da error. Gestiona empresas desde `/api/v2/admin/...` indicando la empresa en la peticion. Para ver lo que ve un rol en una empresa usa "ver como" `manager` o `worker` (solo lectura, R-ACC-44 a R-ACC-49), suplanta o usa los usuarios demo; "ver como" no le crea membresia | Cerrado | 2.2, Repaso 2026-11-25 (D2), #440 | objetivo (hoy `seed.py` lo hace manager y `access_policy.py` da bypass en rutas normales) |
| R-ACC-27 | Los unicos roles de empresa son `manager` y `worker`; el rol admin de empresa no existe. Modificada 2026-11-22 (P3): antes decia que el rol `admin` de membresia existia y se trataba como `manager` | Cerrado | 2.2, P3 | `backend/access_policy.py:normalize_member_role` y el enum `CompanyRole` aun lo contienen: objetivo |
| R-ACC-28 | Un endpoint que exige rol worker admite tambien al manager: su rol incluye el de worker | Cerrado | 3.1 | `backend/access_policy.py:authorize_company` (`_ROLE_RANK`) |
| R-ACC-29 | Solo el PA cambia el rol de una membresia | Cerrado | 2.2 | `backend/routers/v2/members.py:set_member_role` |
| R-ACC-30 | Un usuario no puede cambiar su propio rol de plataforma | Cerrado | 2.2 | `backend/routers/v2/user_schemas.py:MyProfileUpdateIn` (sin `role`), `backend/src/access/domain/services/platform_admin_invariants.py:ensure_platform_admin_invariants` |
| R-ACC-31 | Un PA no puede desactivarse a si mismo (403) | Cerrado | 3.4 | `backend/src/access/domain/services/platform_admin_invariants.py:ensure_platform_admin_invariants` |
| R-ACC-32 | Ningun cambio puede dejar la plataforma sin PA activo (409) | Cerrado | 3.4 | `backend/src/access/domain/services/platform_admin_invariants.py:ensure_platform_admin_invariants` |
| R-ACC-64 | El manager anade y desactiva workers de su empresa activa; nunca cambia el rol de una membresia (403). Que tampoco de de alta a un manager es inferencia de la matriz y de P6 ("solo workers") | Cerrado | P6 | objetivo (hoy solo el PA anade y desactiva miembros) |
| R-ACC-65 | El rol de PA solo se concede por seed o comando de servidor, y queda auditado; ningun endpoint de la aplicacion lo concede, tampoco a un PA | Cerrado | P5 | `backend/routers/v2/user_schemas.py:UserUpdateIn` (422 al intentar conceder `admin`), `backend/src/access/application/use_cases/user/update_user.py:UpdateUserUseCase`, `backend/scripts/grant_platform_admin.py:grant_platform_admin`, `backend/seed.py:seed_initial_data` |

### Empresa activa

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-33 | La empresa activa es la del claim `cid`; el backend nunca la toma de la URL | Cerrado | 3.3, O2 | `backend/auth.py:_attach_context`, `backend/routers/deps.py:authorize` |
| R-ACC-34 | En login y 2FA, el `company_id` del cliente es una sugerencia: vale si es membresia activa de empresa activa; si no, la primera por `sort_order` | Cerrado | 3.3 | `backend/auth.py:resolve_active_company` |
| R-ACC-35 | Un usuario sin membresia activa en ninguna empresa activa recibe un token sin `cid` | Cerrado | 3.3 | `backend/auth.py:resolve_active_company` |
| R-ACC-36 | Un usuario sin empresas puede iniciar sesion y ve "No estas vinculado a ninguna empresa" | Cerrado | 3.4 | `frontend/src/app/(app)/layout.tsx` |
| R-ACC-37 | El PA inicia sesion siempre sin `cid` (no puede tener empresa activa) y opera desde `/api/v2/admin/...` indicando la empresa en cada peticion | Cerrado | 3.3, Repaso 2026-11-25 (D2) | `backend/src/access/application/use_cases/auth/issue_session.py:IssueAuthSessionUseCase` (`force_none`); API de admin: objetivo |
| R-ACC-38 | La empresa activa solo cambia con `POST /auth/switch-scope`, que emite tokens nuevos; el rol nunca lo envia el cliente | Cerrado | 3.3 | `backend/routers/v2/auth.py:switch_scope`, `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase` |
| R-ACC-39 | `switch-scope` de un no PA: sin `company_id` 400; empresa inexistente o sin membresia activa 403; empresa suspendida 403 | Cerrado | 3.3 (P-4) | `backend/routers/v2/auth.py:switch_scope`, `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase` |
| R-ACC-40 | El PA no fija empresa activa con `switch-scope` (no puede tener `cid`); gestiona cualquier empresa (incluidas suspendidas; empresa inexistente responde 404) desde `/api/v2/admin/...` indicando la empresa en la peticion | Cerrado | 3.3 (P-4), Repaso 2026-11-25 (D2) | `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase` (hoy `switch-scope` aun emite `cid` al PA) |
| R-ACC-41 | Con `cid`, quien no es PA recibe 403 en otra empresa hasta cambiar a ella, sea cual sea el rol exigido | Cerrado | 3.3 | `backend/routers/deps.py:authorize` |
| R-ACC-42 | Al suplantar se entra en la primera empresa del suplantado (mismo criterio que su login, R-ACC-34) y `switch-scope` permite cambiar entre las empresas activas de ese usuario, siempre en solo lectura y dentro de los 10 min | Cerrado | Repaso 2026-11-25 (D3) | `backend/src/access/application/use_cases/auth/impersonate_user.py:ImpersonateUserUseCase`, `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase` |
| R-ACC-43 | La ultima empresa la guarda el navegador en `localStorage` (`lastCompanyId`) y se envia en el login; nada se guarda en servidor | Cerrado | 3.3 | `frontend/src/lib/last-company.ts`, `frontend/src/context/AuthContext.tsx` |
| R-ACC-105 | Como el PA no tiene empresa activa (R-ACC-26, R-ACC-37), sus preferencias de avisos viven en `admin_notification_preferences` (una fila por PA, sin `company_id`), no en `push_preferences`. Solo las lee y escribe el propio PA actuando con `GET` y `PUT /api/v2/admin/notification-preferences/me`; en "ver como" y en suplantacion responde 403, y manager y worker reciben 403. Sin fila: push apagado y categorias y correo activos. Los avisos de plataforma (`kind` `pa_*`) se guardan en `notification_events` con `company_id` NULL y no cuentan en los contadores por empresa | Cerrado | #467 | `backend/routers/v2/admin/notification_preferences.py`, `backend/src/push/domain/admin_notification_policy.py`, `backend/src/push/application/use_cases/enqueue_platform_admin_notification.py` |

### Ver como

P4 (2026-11-22) retiraba "ver como" y el claim `view_as`, pero el codigo lo
mantuvo. #440 lo recupera como modo de solo lectura del PA para revisar y dar
soporte a una empresa (sobre todo autonomas sin manager real), junto a la
suplantacion de solo lectura (R-ACC-66 a 68) y los usuarios demo (R-ACC-69).

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-44 | Solo el PA usa "ver como"; `switch-scope` con `view_as` de otro usuario responde 403. El manager no tiene "entrar como worker" | Cerrado | 3.1, P4, #440 | `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase` |
| R-ACC-45 | "Ver como" exige empresa: `view_as` sin `company_id` responde 422 | Cerrado | 3.1, P4, #440 | `backend/src/access/application/use_cases/auth/switch_scope.py:SwitchScopeUseCase`, `backend/auth.py:generate_user_tokens` |
| R-ACC-46 | Los roles de "ver como" son `worker` y `manager` | Cerrado | 3.1, P4, #440 | `backend/access_policy.py:VIEW_AS_ROLES` |
| R-ACC-47 | En "ver como", toda peticion con metodo distinto de GET, HEAD u OPTIONS responde 403, salvo `switch-scope`, `logout` y `refresh-token`. La regla equivalente para la suplantacion es R-ACC-66 | Cerrado | 3.1, P4, #440 | `backend/access_policy.py:assert_view_as_read_only`, `VIEW_AS_WRITE_ALLOWLIST` |
| R-ACC-48 | En "ver como" el PA tiene los permisos de lectura del rol elegido solo en la empresa del `cid` y pierde los de PA (`/api/v2/admin/...` responde 403). `GET /v2/me/companies` le devuelve solo esa empresa con `role` igual al rol elegido, y el frontend lo trata como ese rol, no como PA | Cerrado | 3.1, P4, #440 | `backend/routers/deps.py:acting_platform_admin`, `backend/access_policy.py:authorize_company`, `backend/routers/v2/companies.py:read_my_companies`, `frontend/src/lib/acting-platform-admin.ts:isActingPlatformAdmin` |
| R-ACC-49 | En "ver como" worker, los turnos "propios" que se muestran son los del PA | Cerrado | 3.1, P4, #440 | `backend/routers/v2/work_log_scope.py:resolve_work_log_scope` |

### Suplantacion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-50 | Solo el PA suplanta (`POST /admin/impersonate/{user_id}`); otro usuario recibe 403 | Cerrado | 3.4, FRD RF-07 (eliminado, ver historial de git) | `backend/routers/v2/admin/users.py:impersonate_user_admin`, `backend/src/access/application/use_cases/auth/impersonate_user.py:ImpersonateUserUseCase` |
| R-ACC-51 | El token de suplantacion lleva `scope = impersonated`, `admin_user_id` del PA y caduca a los 10 min | Cerrado | 3.4, FRD RF-07 (eliminado, ver historial de git) | `backend/src/access/infrastructure/security/auth_services.py:AuthTokenService.create_impersonation_tokens` |
| R-ACC-52 | La sesion del PA se guarda en `admin_access_token` y `admin_refresh_token`, y `POST /admin/stop-impersonation` la restaura. El fin de la suplantacion exige sesion (`get_current_user`) y revoca la sesion suplantada (#227). `logout` invalida tambien el respaldo: su access pasa a la lista negra y la sesion de su refresh se revoca (#264) | Cerrado | FRD RF-07 (eliminado, ver historial de git), #264 | `backend/routers/v2/admin/users.py:impersonate_user_admin`, `backend/routers/v2/auth.py:stop_impersonation`, `backend/src/access/application/use_cases/auth/stop_impersonation.py:StopImpersonationUseCase`, `backend/src/access/application/use_cases/auth/logout.py:LogoutUseCase` |
| R-ACC-87 | El PA no puede suplantarse a si mismo ni suplantar a otro PA: responde 403 | Cerrado | #227 | `backend/src/access/application/use_cases/auth/impersonate_user.py:ImpersonateUserUseCase` |
| R-ACC-53 | **Retirada (P4, 2026-11-22), sustituida por R-ACC-66 y R-ACC-67.** Crear, editar o borrar turnos durante una suplantacion registra en `audit_logs` el usuario suplantado y el PA. Con la suplantacion de solo lectura ya no hay escrituras que registrar | Retirada | 3.4, P4 | `backend/routers/work_logs.py:record_impersonation_audit` |
| R-ACC-66 | Durante una suplantacion toda peticion con metodo distinto de GET, HEAD u OPTIONS responde 403, salvo `stop-impersonation`, `logout` y `switch-scope` entre las empresas del suplantado (R-ACC-42); el refresh no entra aqui (#79) | Cerrado | P4, Repaso 2026-11-25 (D3) | `backend/access_policy.py:assert_impersonation_read_only`, `IMPERSONATION_WRITE_ALLOWLIST` |
| R-ACC-67 | Cada suplantacion queda auditada: inicio y fin se registran en `audit_logs` con el PA y el usuario suplantado. El fin se registra una sola vez por token: tras auditarlo, el access y el refresh de suplantacion pasan a la lista negra (como minimo la vida del refresh, aunque ya hayan caducado); si al pedir `stop-impersonation` o `logout` alguno ya esta en la lista negra, no se vuelve a auditar (#237). `logout` durante una suplantacion tambien audita el fin con la misma regla. Un token de suplantacion con iat anterior a la vida del refresh no sirve para `stop-impersonation` ni se audita (#242) | Cerrado | P4, #237, #242 | `backend/src/access/application/use_cases/auth/impersonate_user.py:ImpersonateUserUseCase`, `backend/src/access/application/use_cases/auth/stop_impersonation.py:StopImpersonationUseCase`, `backend/src/access/application/use_cases/auth/logout.py:LogoutUseCase` |
| R-ACC-68 | Durante una suplantacion el frontend muestra un banner visible con el usuario suplantado y la salida | Cerrado | P4 | `frontend/src/components/view-as-banner.tsx:ViewAsBanner` |
| R-ACC-69 | No existe marca de "empresa de prueba". El alta inicial crea una empresa normal llamada "Demo" con un manager y un worker demo, con correos de un dominio propio (el validador rechaza `.invalid`, `.test` y `.local`) y sin correo de bienvenida; el PA los usa para ver lo que ve cada rol | Cerrado | P4, Repaso 2026-11-25 (D4, ronda 2 1.2) | objetivo |
| R-ACC-103 | Iniciar una suplantacion (`POST /api/v2/admin/impersonate/{user_id}`) exige un motivo no vacio (`reason`, maximo 500 caracteres) que se registra en el evento `impersonation.started` de `audit_logs` junto con la caducidad prevista; sin motivo responde 422. Complementa R-ACC-67 y ADR-0012 | Confirmar | #406 | objetivo (hoy el endpoint no recibe motivo) |

### Que ve cada rol

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-54 | La vista completa de la empresa solo la recibe el PA (desde `/api/v2/admin/...`); manager y worker reciben la reducida en `GET /companies/{id}` (para el selector de empresas rige R-ACC-81) | Cerrado | 9, O5, P4, Repaso 2026-11-25 (D1, D9) | `backend/routers/v2/companies.py:read_company` |
| R-ACC-55 | La vista reducida lleva `id`, `name`, `is_managed` y, en solo lectura, `worklog_definitions` y `tax_config`; no lleva `settings` (O19) ni ajustes de interfaz (S9). Para el worker de una empresa autonoma informa `has_single_active_member` (si es el unico miembro activo, R-ACC-72); en los demas casos es nulo | Cerrado | 9, O5, S9, O19, Repaso 2026-11-25, #466 | `backend/routers/v2/schemas.py:CompanyReduced` |
| R-ACC-56 | `is_active` de la empresa solo lo ve el PA; manager y worker no lo ven | Cerrado | 9, O14 | la vista reducida (`backend/routers/v2/schemas.py:CompanyReduced`) no lo expone |
| R-ACC-57 | `fiscal_id` no existe en ninguna respuesta | Cerrado | 9 | columna borrada (PR-23, `backend/scripts/repair_fiscal_id.py`) |
| R-ACC-58 | Las tarifas de todos los miembros las ven PA y manager; el worker recibe 403 | Cerrado | 9 | `backend/routers/v2/members.py:list_rates` |
| R-ACC-59 | Empresas de otro usuario: el PA ve todas; el worker recibe 403 | Cerrado | 9 | `backend/routers/v2/companies.py:read_user_companies` |
| R-ACC-60 | Empresas de otro usuario, para el manager: solo ve su empresa activa y ninguna otra del usuario | Cerrado | 9, O14 | `read_user_companies` limita a la empresa del token |
| R-ACC-61 | En las rutas normales, empresa inexistente, ajena o sin membresia responde el mismo 403; el 404 solo lo recibe el PA en la API de administracion (`/api/v2/admin/...`) | Cerrado | 9 (P-5), Repaso 2026-11-25 (D2) | `backend/access_policy.py:authorize_company`; dashboard: `backend/routers/v2/dashboard.py` |
| R-ACC-62 | El parte diario del worker no incluye las claves de importe (en el modulo, solo descripcion, horas y tipo de turnos ajenos, R-ACC-78); el de manager y PA si | Cerrado | 9 (P-14), S8 | `backend/routers/v2/daily_report.py:read_daily_report` |
| R-ACC-63 | Los 403 no devuelven datos internos (`is_manager`, ids de usuario); el `detail` es un texto claro | Cerrado | 9 | `backend/access_policy.py` (`MSG_*`) |
| R-ACC-78 | Se separan las paginas del parte diario: `/daily-report` es la del modulo `worker_daily_report` (el worker ve descripcion, horas y tipo de los turnos ajenos, sin importes y sin abrir el detalle, R-ACC-62); el manager tiene su calendario (`/manager/calendar` o similar) con vista de dia por defecto que hace de parte diario | Cerrado | S8, Repaso 2026-11-25 (D8, ronda 2 1.4) | objetivo; ver R-ACC-62 |
| R-ACC-81 | El selector de empresas (`GET /v2/me/companies`) devuelve solo `id` de empresa, `name` y `role` del usuario, sacados de sus membresias activas (al PA en "ver como", solo la empresa del `cid`, R-ACC-48); ningun otro dato sale de una empresa que no es la activa | Cerrado | Repaso 2026-11-25 (D9, ronda 2 1.5) | objetivo (hoy `read_my_companies` devuelve `CompanyReduced` completo) |
| R-ACC-101 | El PA no crea, edita, recalcula ni borra turnos de una empresa, ni edita tarifas de miembros ni envia difusiones push en rutas operativas (`/api/v2/work-logs...`, `/api/v2/companies/{id}/members/{uid}/rates`, `/api/v2/companies/{id}/notifications/broadcast`): responde 403 | Confirmar | #406 | objetivo (hoy `access_policy.py:authorize_company` concede bypass al PA) |
| R-ACC-102 | El PA no lee directamente turnos, resumenes, informes, facturacion, dashboard ni partes diarios de una empresa (`/api/v2/work-logs...`, `/api/v2/companies/{id}/dashboard-summary`, `/api/v2/companies/{id}/daily-report`); para soporte operativo utiliza solo la suplantacion de solo lectura auditada (R-ACC-66 a R-ACC-68). Si se confirma, revisa R-ACC-58 y R-ACC-62 | Confirmar | #406 | objetivo (hoy el PA tiene lectura directa sin auditoria) |

### Modo de empresa y ajustes

`is_managed` se mantiene (S7). La empresa **gestionada** es la `is_managed =
true`; la **autonoma** es la `is_managed = false` (ver el glosario). No
hay modo "personal". Detalle en la seccion 8 de
[revision-base.md](../producto/revision-base.md).

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-70 | En una empresa gestionada el worker es espectador en todo: no crea, edita ni borra turnos y no edita su tarifa, su bruto/neto ni sus impuestos (403) | Cerrado | S7, T1, P7 | `backend/access_policy.py:can_write_work_log` (llamado desde `backend/routers/v2/work_logs.py`), `can_edit_member_rates` |
| R-ACC-71 | En una empresa autonoma el worker crea, edita y borra sus propios turnos y edita su tarifa, su bruto/neto y sus impuestos propios; no toca los de otros | Cerrado | S7, T1, P7 | `backend/access_policy.py:can_write_work_log` (llamado desde `backend/routers/v2/work_logs.py`), `can_edit_member_rates` |
| R-ACC-72 | El manager edita los tipos de turno, los impuestos (`worklog_definitions`, `tax_config`) y los ajustes de empresa (`settings`) de su empresa activa mediante un endpoint propio. El PA los crea en el alta. Ademas, el worker de una empresa autonoma edita solo `worklog_definitions` (tipos de turno y pluses) de su empresa activa, y consulta su uso, si es el unico miembro activo; si la empresa es gestionada o tiene mas miembros activos recibe 403. Sigue siendo `worker` (R-ACC-77) | Cerrado | S1, Repaso 2026-11-25 (ronda 2 2.8), #466 | `backend/routers/v2/companies.py:update_company_manager_settings`, `update_worklog_definitions`, `backend/access_policy.py:can_edit_worklog_definitions` |
| R-ACC-73 | Los endpoints de R-ACC-72 no aceptan `is_active`, `is_managed` ni ajustes de plataforma: solo el PA los cambia. El de tipos de turno (`PUT /companies/{id}/worklog-definitions`) solo acepta `worklog_definitions`; cualquier otro campo da 422 | Cerrado | S1, Repaso 2026-11-25 (ronda 2 2.8), #466 | `backend/routers/v2/companies.py:update_company_manager_settings`, `backend/routers/v2/worklog_definition_schemas.py:CompanyWorklogDefinitionsIn` |
| R-ACC-74 | En empresa gestionada el miembro no toca impuestos y el servidor rechaza un override con nombre que no exista en `tax_config` de la empresa; al quitar un impuesto de la empresa se limpian los overrides huerfanos. En empresa autonoma el miembro puede cambiar porcentajes y crear impuestos propios con nombre nuevo (solo aplican a sus turnos). Si una empresa pasa de autonoma a gestionada, los impuestos propios se conservan pero dejan de ser editables por los miembros; el manager decide si los quita | Cerrado | S4, Repaso 2026-11-25 (D5) | objetivo (`backend/contracts.py:validate_tax_overrides` acepta hoy cualquier nombre en cualquier modo) |

### Alta publica B2C

El B2C no es otro producto: es un alta automatica de usuario, empresa autonoma y membresia `worker`. Desde #202 el registro es visible: enlace "Crear cuenta" en el login, pantallas `/register` y `/verify-email` y boton "Continuar con Google" (R-ACC-80).

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-ACC-75 | El alta publica (`POST /api/v2/auth/register`) crea en una sola transaccion el usuario (`role = user`, `is_active = true`, `email_verified_at` nulo), una empresa autonoma (`is_managed = false`) con el nombre "Empresa de `<Nombre> <Apellido>`" (recortado a 120 caracteres) y su unica membresia activa como `worker`, sin manager | Cerrado | P1, Repaso 2026-11-25 (D6), #200 | `backend/routers/v2/auth.py:register`, `backend/src/access/application/use_cases/auth/register_user.py:RegisterUserUseCase` |
| R-ACC-76 | La empresa del alta publica nace con `tax_config = {}`, `settings` vacio y tres tipos de turno activos sin pluses (`options` vacio): `por_horas` ("Por horas", `hours`), `por_dias` ("Por dias", `days`) y `fijo` ("Fijo", `fixed`) | Cerrado | P1, #200 | `backend/src/company/application/use_cases/autonomous_company.py:default_public_worklog_definitions` |
| R-ACC-77 | Al principio el usuario del alta publica no es `manager` ni `admin` de su empresa; recibe el rol de `manager` cuando contrata un plan de pago (se resuelve por rol, no por modo) | Cerrado | P1, O16, Repaso 2026-11-25, #200 | `backend/src/access/application/use_cases/auth/register_user.py:RegisterUserUseCase` |
| R-ACC-80 | El registro publico admite correo y contrasena y Google (OAuth, reutilizando el cliente OAuth de Vesotel con la URL de retorno de este portal) en la misma entrega | Cerrado | Repaso 2026-11-25 (D7), #202 | `frontend/src/app/(auth)/register/page.tsx`, `frontend/src/app/(auth)/verify-email/page.tsx`, `backend/routers/v2/oauth.py`, `backend/src/access/application/use_cases/auth/google_sign_in.py:GoogleSignInUseCase` |
| R-ACC-83 | El estado "sin verificar" es `users.email_verified_at` nulo (`users.is_active` sigue significando cuenta suspendida). `POST /api/v2/auth/token` rechaza con 403 y mensaje propio al usuario no PA sin verificar y no emite tokens; los usuarios existentes, los creados por PA/seed y el PA siguen entrando | Cerrado | #200 | `backend/src/access/application/use_cases/auth/issue_session.py:IssueAuthSessionUseCase`, `backend/models.py:User` |
| R-ACC-84 | `POST /api/v2/auth/register` responde siempre 202 con el mismo mensaje exista o no el correo (sin pisar cuentas previas e igualando el coste de hash). El alta en BD (usuario, empresa, membresia, tipos de turno, token y auditoria) es una transaccion atomica: si falla cualquier paso de BD se revierte todo; el correo se envia despues del commit en segundo plano y, si falla el envio, solo se registra en el log el id del usuario (sin correo ni token), la cuenta queda sin verificar (202, nunca 500) y el usuario puede reenviarlo por `resend-verification`. Si el visitante tiene una invitacion pendiente, crea igualmente su empresa propia y no acepta la invitacion; tras verificar el correo, la acepta por `accept_invitation` (R-MEM-23) | Cerrado | #200 | `backend/routers/v2/auth.py:register`, `backend/src/access/application/use_cases/auth/register_user.py:RegisterUserUseCase` |
| R-ACC-85 | La confirmacion (`POST /api/v2/auth/verify-email`) usa un token de un solo uso guardado como hash SHA-256 en `email_verification_tokens` con caducidad de 24 h; un token ya usado, caducado o inexistente devuelve el mismo error 400 generico sin distinguir causa | Cerrado | #200 | `backend/routers/v2/auth.py:verify_email`, `backend/src/access/application/use_cases/auth/verify_email.py:VerifyEmailUseCase`, `backend/src/access/domain/entities/email_verification.py:EmailVerificationToken` |
| R-ACC-86 | `POST /api/v2/auth/resend-verification` responde siempre 202 con respuesta uniforme (igualando el trabajo de BD cuando no procede enviar); si la cuenta existe, esta activa y sigue sin verificar, invalida los tokens previos (`used_at`) y guarda el nuevo token de 24 h en una transaccion, y envia el enlace tras el commit en segundo plano (si el envio falla solo registra el id de usuario y responde 202) | Cerrado | #200 | `backend/routers/v2/auth.py:resend_verification`, `backend/src/access/application/use_cases/auth/resend_verification.py:ResendVerificationUseCase` |
| R-ACC-90 | `POST /api/v2/auth/register` y `POST /api/v2/auth/resend-verification` admiten como maximo 3 peticiones por hora por correo normalizado (sin espacios y en minusculas), con un contador en Redis por endpoint y caducidad de 1 h; la cuarta responde 429 con cabecera `Retry-After` (segundos hasta que caduca el contador). El contador se incrementa antes de consultar la BD, igual exista o no el correo, asi que el limite no revela que correos estan registrados (R-ACC-84, R-ACC-86). La clave de Redis lleva el SHA-256 del correo, nunca el correo en claro. La normalizacion no pliega alias (`nombre+x@`, puntos de Gmail): cada alias tiene su propio contador y frente a altas masivas con alias el tope efectivo es el del gateway por IP. El backend no lleva un segundo contador por IP: el limite por IP es el de `register_zone` del gateway (R-ACC-93) | Cerrado | #201, ADR-0011 | `backend/src/access/application/use_cases/auth/abuse_limits.py`, `backend/src/access/infrastructure/redis_rate_limiter.py:RedisRateLimiter`, `RegisterUserUseCase`, `ResendVerificationUseCase` |
| R-ACC-91 | Si Redis no responde al contar, el registro y el reenvio se cierran: responden 503 y no crean usuario, empresa, membresia ni token, ni envian correo. Tras un fallo, el limitador respeta la espera de `RedisManager` (30 s) y responde 503 sin volver a intentar la conexion, para no bloquear el backend con el timeout en cada peticion | Cerrado | #201, ADR-0011 | `backend/src/access/infrastructure/redis_rate_limiter.py:RedisRateLimiter` |
| R-ACC-92 | El registro y el reenvio rechazan con 422 y un mensaje generico, que no revela la lista, los correos de dominios desechables. La lista es un fichero de datos versionado (`backend/data/disposable_domains.txt`, sin consultas externas); se compara en minusculas y bloquea tambien los subdominios de un dominio de la lista. El rechazo no crea nada ni cuenta para R-ACC-90 | Cerrado | #201 | `backend/disposable_domains.py:is_disposable_email`, `backend/src/access/application/use_cases/auth/abuse_limits.py:check_registration_abuse` |
| R-ACC-93 | El gateway limita `register` y `resend-verification` por IP real en una zona propia, `register_zone` (5 por minuto, rafaga de 4, 429), mas estricta que `auth_zone`, de la que salen. Sin captcha por ahora: se reevalua si hay abuso real | Cerrado | #201, ADR-0011 | `gateway/nginx.conf`, `gateway/nginx.dev.conf` (`$register_limit_key`) |
| R-ACC-94 | El alta y la entrada con Google (`GET /api/v2/auth/google/start` y `/callback`) usan el cliente OAuth de Vesotel con credenciales solo por entorno (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`). Si falta alguna, ambos responden 503 con mensaje claro y el registro con correo y contrasena sigue funcionando. El `state` viaja en una cookie HttpOnly de corta duracion y el retorno lo compara antes de intercambiar el codigo; el destino tras entrar (`next`) solo admite rutas relativas del portal. El gateway limita ambos endpoints por IP real en `auth_zone` (10 por minuto, rafaga de 5, 429), porque cada `callback` con un `code` inventado provoca una llamada saliente al endpoint de token de Google | Cerrado | #202, #271 | `backend/routers/v2/oauth.py`, `backend/src/access/infrastructure/google_oauth_provider.py`, `gateway/nginx.conf`, `gateway/nginx.dev.conf` (`$auth_limit_key`) |
| R-ACC-95 | Google cuenta como correo verificado: si Google no confirma `email_verified`, se rechaza. Con un correo nuevo se crea, con el mismo caso de uso del alta publica, usuario con `email_verified_at` ya informado, empresa autonoma y membresia `worker` (R-ACC-75 a R-ACC-77), sin token de verificacion, y la cuenta queda ligada al identificador estable de Google (`sub`, en `users.google_sub`, unico). Si ese `sub` ya esta ligado a otra cuenta con otro correo, se rechaza con `google_error=google_account_mismatch` y no se crea cuenta | Cerrado | #202, #272 | `backend/src/access/application/use_cases/auth/google_sign_in.py:GoogleSignInUseCase`, `backend/src/access/application/use_cases/auth/register_user.py` |
| R-ACC-96 | Con un correo ya registrado, Google inicia sesion en esa cuenta solo si su correo esta verificado (`users.email_verified_at` no nulo); si no, no se enlaza ni se inicia sesion y se muestra el mensaje de cuenta sin verificar. Nunca se crea una segunda cuenta. Si la cuenta ya tiene `google_sub` y no coincide con el `sub` de la identidad, se rechaza con `google_error=google_account_mismatch` sin iniciar sesion ni modificar la cuenta (un correo que cambie de dueno en Google no da acceso). Una cuenta sin `google_sub` lo guarda en el primer acceso valido, despues de comprobar suspension y verificacion; si no se puede guardar porque el `sub` ya esta ligado a otra cuenta, se rechaza igual. La entrada por Google respeta la suspension (R-ACC-10) y el segundo factor (`/verify-2fa`) | Cerrado | #202, #272 | `backend/src/access/application/use_cases/auth/google_sign_in.py:GoogleSignInUseCase`, `backend/src/access/application/use_cases/auth/issue_session.py:IssueAuthSessionUseCase` |
| R-ACC-97 | El feed de calendario (`GET /api/v2/calendar-feed/{token}.ics`) es la unica lectura de turnos sin sesion: se autentica con un token propio de la membresia, nunca con el JWT de sesion. El token se genera con `secrets.token_urlsafe(32)`, se muestra una sola vez al crearlo y solo se guarda su SHA-256 en `calendar_feed_tokens`, con clave `(user_id, company_id)`: un token por membresia. Usuario y empresa salen siempre de la fila del token, nunca de la URL (R-ACC-33): el token de una empresa no da acceso a otra del mismo usuario | Cerrado | #128 | `backend/routers/v2/calendar_feed.py:feed_router`, `backend/src/work_log/application/use_cases/get_calendar_feed.py:GetCalendarFeedUseCase`, `backend/src/work_log/infrastructure/calendar_feed_access_repository.py` |
| R-ACC-98 | El feed responde 404 con el mismo cuerpo y cabeceras si el token no existe, se revoco o se regenero, o si el usuario, la membresia o la empresa estan inactivos (R-MEM-17, R-ACC-19): no distingue el motivo. Con token valido responde `text/calendar` (RFC 5545) con los turnos propios de esa membresia entre 3 meses atras y 12 adelante: etiqueta del tipo (o su codigo si no tiene definicion ni etiqueta), fechas, horas y descripcion, sin importes, tarifas, `calculation_snapshot` ni `extra_data` (R-TUR-32). Las dos respuestas llevan `Cache-Control: private, no-store` y `Referrer-Policy: no-referrer` | Cerrado | #128, #375 | `backend/routers/v2/calendar_feed.py`, `backend/src/work_log/application/use_cases/get_calendar_feed.py`, `backend/src/work_log/domain/services/icalendar_serializer.py` |
| R-ACC-99 | El usuario consulta, crea o regenera y revoca el token de su membresia en la empresa activa (`GET`, `POST` y `DELETE /api/v2/me/calendar-feed`), con la empresa del claim `cid` (R-ACC-33) y membresia activa (si no, 403). Regenerar sustituye el hash y el token anterior deja de valer. Crear y revocar son escrituras: 403 en "ver como" y en suplantacion (R-ACC-66). El estado nunca devuelve el token ni su hash | Cerrado | #128 | `backend/routers/v2/calendar_feed.py:me_router`, `backend/src/membership/application/use_cases/create_calendar_feed_token.py`, `revoke_calendar_feed_token.py`, `get_calendar_feed_token_status.py` |
| R-ACC-100 | El token del feed no queda en los registros: el gateway sirve `/api/v2/calendar-feed/` en una location propia con `access_log off` y zona `calendar_feed_zone` (30 por minuto por IP real, rafaga de 10, 429), y el backend sustituye el token por `[redacted]` en el log de acceso de uvicorn, en el log de peticiones y en el de errores no controlados | Cerrado | #128, ADR-0011 | `gateway/nginx.conf`, `gateway/nginx.dev.conf`, `backend/log_redaction.py`, `backend/main.py`, `backend/request_id.py` |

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
| Usuario de Google completa el enlace de `password-setup-email` | `has_password` pasa a `true`, revoca todas las sesiones activas y permite login con correo y contrasena | R-ACC-104 |

## Relacion con otras entidades

- Empresa (`R-EMP`): suspension e `is_managed` alimentan las comprobaciones de R-ACC-19 y las de escritura.
- Membresia (`R-MEM`): rol y `is_active` deciden R-ACC-18, R-ACC-21, R-ACC-22 y R-ACC-23.
- Modulo (`R-MOD`): `require_module` aplica R-ACC-24.
- Auditoria (`R-AUD`): R-ACC-53 escribe en `audit_logs`.
