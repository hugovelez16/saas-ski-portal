# Dossier de producto: Clases Vesotel (saas-ski-portal)

Inventario funcional y tecnico del software en su estado actual (rama `develop`), contrastado con el codigo del repositorio y los ADRs vigentes. Las capacidades parciales o pendientes se detallan exclusivamente en la seccion final de estado y limites.

---

## 1. Multiempresa

- **Aislamiento por empresa (`tenant`)**: cada escuela (`companies`) aisla sus miembros, turnos, tarifas, suscripciones de modulos, preferencias push e informes. El identificador de empresa activa viaja en el claim `cid` del token JWT (`backend/auth.py`), nunca en la URL (ADR-0004, `R-ACC-33`).
- **Anti-enumeracion**: una empresa inexistente, ajena o sin membresia activa devuelve `403` uniforme para usuarios normales y gestores (`backend/access_policy.py:authorize_company`); solo el administrador de plataforma recibe `404` desde la API de administracion (`/api/v2/admin/`). La membresia se comprueba antes que la suspension.
- **Cambio de contexto**: un usuario con varias membresias activas cambia de empresa activa mediante `POST /api/v2/auth/switch-scope`, que emite tokens nuevos validando la membresia contra base de datos. El navegador recuerda la ultima empresa usada en `localStorage` (`lastCompanyId`).
- **Modos de empresa (`is_managed`, ADR-0009)**:
  - **Gestionada (`is_managed = true`)**: la direccion registra y edita turnos y fija tarifas; los trabajadores consultan sus turnos e importes sin modificarlos.
  - **Autonoma (`is_managed = false`)**: cada trabajador registra, edita y borra sus propios turnos y configura sus tarifas, bruto/neto e impuestos propios.
  - Solo el administrador de plataforma cambia `is_managed` (accion auditada sin recalcular turnos historicos).
- **Ciclo de vida y ajustes**:
  - **Suspension (`is_active = false`)**: bloquea el acceso de responsables y trabajadores conservando membresias y turnos.
  - **Borrado protegido**: `DELETE /api/v2/companies/{id}` responde `409` si existen miembros, turnos o suscripciones asociadas (sin borrados en cascada).
  - **Separacion de ajustes (`backend/contracts.py`)**: `CompanySettings` (`default_is_gross`, editable por responsable y administrador) frente a `PlatformSettings` (`plan`, `limits`, `modules`, solo administrador de plataforma). No existen `owner_id` ni `fiscal_id`.

## 2. Administrador de plataforma y membresias con sus roles

- **Administrador de plataforma (PA)**: usuarios con `users.role = admin` sin membresias en empresas (`R-ACC-26`). Sus operaciones viven bajo `/api/v2/admin/` y `/admin/*`. El rol de PA no se concede desde ningun endpoint de la aplicacion: solo por el sembrado inicial (`backend/seed.py`) o el script `backend/scripts/grant_platform_admin.py` (con auditoria `user.platform_admin_granted`). El ultimo PA activo no puede desactivarse a si mismo ni ser desactivado (`platform_admin_invariants.py`).
- **Roles de empresa**: `manager` (responsable de la escuela) y `worker` (monitor). El rol `manager` incluye los permisos de `worker`.
- **Tres interruptores de acceso independientes**: `User.is_active` (bloquea toda la plataforma), `CompanyMember.is_active` (bloquea una empresa) y `Company.is_active` (suspende una escuela).
- **Invitaciones por correo**: el responsable invita trabajadores por correo electronico (`company_invitations`, token de un solo uso con hash SHA-256 y caducidad de 7 dias). La respuesta al invitar es uniforme exista o no la cuenta. El responsable puede listar, reenviar o cancelar invitaciones pendientes; al aceptar, el usuario obtiene o reactiva su membresia como `worker` conservando su rol previo si ya existia.
- **Gestion de plantilla**: activacion/desactivacion (conservando turnos e historico en totales), borrado solo si no hay turnos asociados, cambio de rol exclusivo del PA y reordenacion visual mediante `sort_order`.
- **Suplantacion de soporte (`impersonation`)**: el PA puede iniciar una sesion de suplantacion de 10 minutos sobre un usuario no-PA (`POST /api/v2/admin/impersonate/{user_id}`), guardando su sesion original en cookies de respaldo (`admin_access_token`, `admin_refresh_token`) y mostrando un banner fijo en la interfaz (`ViewAsBanner`). Las escrituras quedan bloqueadas con `403` salvo cambiar entre las empresas del suplantado, salir de la suplantacion o cerrar sesion (`assert_impersonation_read_only`), y tanto el inicio como el fin se registran en `audit_logs`.

## 3. Turnos y su personalizacion

- **Tipos de turno dinamicos (`companies.worklog_definitions`)**: cada empresa define sus propios tipos con clave inmutable (1 a 50 caracteres), etiqueta editable (1 a 60 caracteres), unidad (`hours`, `days` o `fixed`), lista de pluses opcionales (`options`) y estado `is_active`. Un tipo puede desactivarse (conserva historico) o borrarse solo si no tiene turnos registrados.
- **Alta individual y en lote**: creacion de un turno o de turnos para varios miembros simultaneamente (`CreateWorkLogBulkUseCase`), generando `group_id` en el servidor y permitiendo edicion en grupo (`apply_to_group`) acotada a la misma empresa.
- **Validaciones y rangos**: `start_date <= end_date` dentro de `2000-01-01` hasta `hoy + 730 dias`; identificadores UUID validados; rechazo de tipos o datos invalidos con `400`/`422`.
- **Solapes y cruce de medianoche**: dos turnos del mismo trabajador pueden solaparse (`R-TUR-23`); el backend crea el turno (`201`) y devuelve `warnings` que la interfaz muestra. En turnos con horas que cruzan medianoche (`start_time > end_time`), `end_date` se ajusta al dia siguiente y la duracion se calcula correctamente.
- **Recalculo controlado**: editar campos descriptivos conserva los importes; si cambian fechas, horas o tipo se recalcula usando el `calculation_snapshot` del turno. Actualizar un turno con las tarifas vigentes exige una accion explicita de recalculo con previsualizacion previa (`POST /api/v2/work-logs/{id}/recalculate-preview`).
- **Listados y paginacion**: limite maximo de 2000 filas por peticion (`limit <= 2000`) con recuento total real en cabecera `X-Total-Count`.

## 4. Notificaciones

- **Suscripciones Web Push (`backend/src/push/`, `push_subscriptions`)**: registro y baja de dispositivos mediante claves VAPID (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`), validacion anti-SSRF del `endpoint` contra servicios push conocidos, envio de prueba (`POST /api/v2/push/test`) y baja automatica al cerrar sesion.
- **Avisos automaticos de turno**: cuando un responsable o PA asigna, modifica o cancela un turno de un trabajador (y la empresa tiene activo el modulo `push_notifications`), se encola un evento en `notification_events` procesado fuera de la peticion (`BackgroundTasks`), con reintentos acotados, desactivacion automatica de suscripciones muertas (`404`/`410`), respaldo opcional por correo para asignacion y cancelacion, y limpieza automatica de eventos de mas de 90 dias.
- **Configuracion por empresa (`company_notification_settings`)**: modo `manual` o `automatico`, respaldo por correo y plantillas por tipo de aviso con variables cerradas (`{empresa}`, `{tipo}`, `{fecha_inicio}`, `{fecha_fin}`).
- **Recordatorio previo**: bucle periodico en el arranque del backend (`lifespan`) que genera recordatorios `work_log_reminder` 60 minutos antes del inicio del turno sin duplicados.
- **Difusiones del responsable**: `POST /api/v2/companies/{company_id}/notifications/broadcast` envia avisos a todo el equipo o a miembros activos seleccionados, con un maximo de 500 destinatarios en la lista, que no se aplica al envio a todo el equipo (pantalla `/manager/notifications`), con validacion de rutas relativas en `url`, limite de 10 difusiones por empresa y hora en Redis y auditoria `notification.broadcast` sin registrar el texto del mensaje.
- **Preferencias individuales (`push_preferences`)**: opt-in desactivado por defecto con fecha de consentimiento y revocacion, activacion independiente para avisos de turno y difusiones, y horas de silencio con zona horaria (aplazando via `deliver_after` y descartando si caduca antes via `expires_at`).
- **Metricas de entrega**: pantalla `/admin/notifications` y endpoint para el PA con eventos enviados, fallidos, descartados, pendientes y suscripciones activas/dadas de baja (rango maximo de 90 dias, sin contenido ni claves).

## 5. Seguridad, sesiones y 2FA

- **Autenticacion JWT RS256**: tokens firmados con clave RSA (`PRIVATE_KEY`/`PUBLIC_KEY` o ficheros en `backend/keys/`), entregados en cookie HttpOnly `access_token` (y respaldo `Authorization: Bearer`). El token de acceso caduca a los 30 minutos y solo contiene `sub`, `cid`, `scope` y `exp` (mas `admin_user_id` en suplantacion).
- **Sesiones y revocacion (`user_sessions`)**: refresh tokens con hash SHA-256 en base de datos y revocacion en lista negra por `jti`. La sesion se renueva con el uso: cada refresh rota el token y alarga 30 dias la caducidad, con un maximo de 90 dias por sesion. Cambiar la contrasena desde `/profile` revoca el resto de sesiones activas manteniendo la actual; restablecer la contrasena por correo (`POST /api/v2/auth/reset-password`, token de un solo uso reclamado atomicamente en Redis) revoca todas las sesiones activas y mitiga enumeracion de cuentas en `forgot-password` y `token`.
- **Verificacion en dos pasos (2FA TOTP)**: implementada con `pyotp` y secretos cifrados en base de datos mediante Fernet (`ENCRYPTION_KEY`). El login con 2FA activo emite un token `2fa_pending` de 5 minutos valido unicamente en `POST /api/v2/auth/verify-2fa`. El PA puede resetear el 2FA de un usuario dejando registro `2fa_reset` en auditoria.
- **Alta publica y verificacion de correo**: `POST /api/v2/auth/register` crea atomicamente usuario sin verificar, empresa autonoma propia y membresia `worker` (`R-ACC-75`), enviando un token de verificacion de un solo uso de 24 horas (hash SHA-256). Rechaza dominios desechables (`backend/data/disposable_domains.txt`) y aplica limite en Redis de 3 peticiones por hora y correo normalizado (con cierre seguro `503` si Redis no responde).
- **Rate limit en gateway Nginx (`gateway/nginx.conf`, `nginx.dev.conf`)**: zonas por IP real (`TRUSTED_PROXIES`, `40-real-ip.sh`) para autenticacion (`auth_zone`, 10/min), registro (`register_zone`, 5/min), refresco (`refresh_zone`, 60/min), feed iCal (`calendar_feed_zone`, 30/min) y API general (`api_zone`, 600/min).

## 6. Calendario y parte diario

- **Calendario con FullCalendar MIT (`frontend/src/components/work-log-calendar/`)**: utiliza unicamente `@fullcalendar/core`, `react`, `daygrid`, `timegrid`, `list` e `interaction` (solo clic en fechas, sin arrastrar y soltar) para las vistas de semana, mes, lista y calendario personal (`/calendar`, `/manager/calendar`).
- **Parte diario por monitor (`DayTimeline`)**: la vista `Dia` de `/manager/calendar` (y `/admin/daily-reports` para el PA) muestra monitores en el eje vertical y horas en el horizontal (6:00-22:00 por defecto, configurable), subfilas para turnos solapados, franja "Todo el dia" para turnos sin horas, recorte en cruces de medianoche, color estable por monitor, indicador de hora actual, importes visibles solo para responsable y PA, y creacion directa de turnos al pulsar un hueco horario.
- **Cuadrante compartido del trabajador (`/daily-report`)**: protegido por el modulo `worker_daily_report`. Muestra en solo lectura los turnos del dia de toda la empresa con tipo, horario y descripcion, omitiendo importes y sin abrir el detalle de turnos ajenos.
- **Feed de calendario iCal (`calendar_feed_tokens`)**: `GET /api/v2/calendar-feed/{token}.ics` expone un feed RFC 5545 (`text/calendar`) sin sesion autenticado mediante token unico por membresia (`secrets.token_urlsafe(32)` mostrado una vez y guardado como SHA-256). Incluye turnos propios de 3 meses atras a 12 meses adelante sin importes ni `extra_data`, responde `404` uniforme si el token o la cuenta/membresia/empresa estan inactivos, desactiva `access_log` en el gateway y redacta el token en los logs del backend.

## 7. Salario, retenciones, variables y snapshots

- **Tarifas por miembro (`company_members.rates_config`)**: diccionario JSONB por clave de tipo de turno (hasta 50 tipos y 64 KB) con `base_rate` (>= 0), `tax_overrides` y `extras` (variables/pluses).
- **Bruto o neto por miembro (`company_members.is_gross`)**: cada miembro tiene un unico modo bruto/neto para todos sus tipos, inicializado desde `companies.settings.default_is_gross` al darse de alta.
- **Impuestos y retenciones**: cada empresa define libremente sus impuestos (`tax_config`, hasta 20 entradas `nombre: fraccion`). En empresa autonoma el trabajador puede ajustar overrides o anadir impuestos propios en `/my-rates`; la suma de tasas efectivas se valida hasta un maximo del 100 % (`R-TAR-16`). Una empresa sin impuestos liquida bruto y neto iguales.
- **Variables / pluses**: cada opcion (`options`) declarada en el tipo de turno fija su modo de calculo, importe fijo o multiplicado por la duracion (`per_unit: true`), y cada miembro su importe en `extras`; se aplica solo cuando el turno activa esa opcion.
- **Motor unico y `calculation_snapshot`**: `work_log_calculation_service.py` liquida todos los importes en servidor usando `Decimal` y redondeo `ROUND_HALF_UP` a 2 decimales (nunca en el cliente y sin importe manual). Cada turno guarda `gross_amount`, `net_amount` y `calculation_snapshot` (version `2.3-free-taxes`) con la tarifa, pluses e impuestos vigentes en ese momento.
- **Totales, facturacion basica e informes**: el dashboard calcula los agregados en servidor agrupando por trabajador y conjunto efectivo de impuestos (`grouped_net_total.py`) e incluye a miembros inactivos marcados como tales. `/manager/billing` ofrece el resumen por miembro y tipo exportable a CSV, y el modulo `reports` (`/manager/reports`) genera informes de empresa o de empleado en PDF (`@react-pdf/renderer`) y CSV. El informe propio (`/reports`) es gratis.

## 8. Version movil

- **PWA instalable**: `manifest.webmanifest` ("Clases Vesotel"), iconos propios y `frontend/public/sw.js` para gestion de avisos Web Push (`push` y `notificationclick` con validacion de rutas relativas). El tutorial de bienvenida y el menu "Mas" incluyen una guia especifica de instalacion en Safari para iPhone (`install-guide-seen:<userId>`).
- **Shell movil (`useMobileLayout`)**: por debajo de 1024 px en orientacion vertical sustituye el menu lateral por una cabecera compacta `indigo-700` con avatar y una barra inferior fija (Inicio, Calendario, boton `+` solo si el rol y modo permiten crear turnos, Turnos y Mas; en PA: Empresas, Usuarios, Modulos y Mas) con objetivos tactiles minimos de 44 px y hoja "Mas" agrupada.
- **Pantallas moviles dedicadas**: tarjetas `WorkLogCard` y hojas inferiores de detalle (`WorkLogDetailSheet`) en `/dashboard`, `/calendar` y `/list` sin tablas ni desbordamiento horizontal a 390 px. En empresas gestionadas el dashboard movil oculta importes.
- **Verificacion E2E movil**: suite Playwright (`npm run test:e2e`, `docs/frontend/e2e-movil.md`) en `390x844` y `844x390` con API mockeada.

## 9. Integracion con Google

- **Flujo OAuth (`backend/routers/v2/oauth.py`, `authlib`)**: `GET /api/v2/auth/google/start` y `/callback` protegen el flujo con `state` en cookie HttpOnly de corta duracion, validacion de redireccion relativa (`next`) y rate limit por IP en `auth_zone`. Si faltan `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` o `GOOGLE_OAUTH_REDIRECT_URI`, responde `503` sin afectar al acceso tradicional.
- **Vinculacion estable (`users.google_sub`)**: el primer acceso valido con Google enlaza el identificador estable `sub` de Google a la cuenta (o crea usuario verificado, empresa autonoma con tipos `por_horas`, `por_dias` y `fijo`, y membresia `worker` si el correo es nuevo). Si un correo ya existente no esta verificado se rechaza el enlace; si el `sub` entra en conflicto con otro usuario, rechaza con `google_error=google_account_mismatch`. Respeta suspensiones de cuenta y el segundo factor (`2FA`).

## 10. Modulos y planes

- **Catalogo y suscripciones (`app_modules`, `module_subscriptions`)**: modulos activos vigentes: `worker_daily_report` ("Cuadrante compartido"), `reports` ("Informes") y `push_notifications` ("Notificaciones push"). Solo el PA gestiona catalogo y suscripciones (`active`, `trial`, `cancelled`, `expired`, con `expires_at` opcional). Los endpoints protegidos aplican `require_module` y una empresa suspendida anula sus modulos.
- **Planes y limites (`PlatformSettings`, `plan_pricing.py`, `plan_limits.py`)**: soporte en codigo para los planes `pista_verde` (10 monitores, 1 responsable), `pista_azul` (25 monitores, 2 responsables), `pista_roja` (tope duro de 50 monitores, responsables ilimitados) y planes personalizados configurados por el PA.
- **Meses activos y pico mensual (`company_plan_months`, `company_monthly_usage`)**: el PA fija los meses activos o inactivos por empresa; el sistema registra el pico simultaneo maximo de monitores y responsables activos en cada mes natural (sube al anadir, reactivar, cambiar rol o aceptar invitacion). En Pista Verde y Pista Azul superar los incluidos devuelve `409` con el importe adicional previsto y, si resulta mas economico, sugiere subir de plan; confirmar (`confirm_over_limit: true`) permite continuar y deja auditoria `member.over_limit_confirmed`.
- **Visibilidad de consumo**: panel de consumo mensual del mes en curso para el responsable en `/manager/billing` (`GET /api/v2/companies/{company_id}/usage`) e informe mensual multi-escuela para el PA en `/admin/usage-report`.

## 11. Asistente de ayuda, ayuda contextual y soporte

- **Asistente de ayuda (`/help`, ADR-0013)**: contexto `backend/src/assistant/` con puerto `AssistantPort` y adaptador `ClaudeCliAssistant` que invoca `claude -p` sin shell, sin herramientas (`--tools ""`), sin acceso a ficheros ni persistencia de sesion, y sin enviar PII ni datos de empresa.
- **Conocimiento y controles**: `MarkdownKnowledgeSource` selecciona fragmentos acotados de `docs/dominio/*.md`, `docs/glosario.md`, `docs/planes-y-precios.md` y `docs/producto/mapa-de-pantallas.md` segun palabras clave y rol (leido desde BD). Aplica limite por usuario en Redis (10/min y 100/dia por defecto, cierre seguro `503` si Redis cae) y semaforo de concurrencia global (`ASSISTANT_MAX_CONCURRENCY`, defecto 4). Sin `ASSISTANT_PROVIDER` o `CLAUDE_CODE_OAUTH_TOKEN`, responde `503`.
- **Ayuda contextual y tutorial**: boton de ayuda siempre accesible (flotante en escritorio, en la cabecera en movil) con resumen de acciones por pagina y rol (`frontend/src/lib/help/content.ts`), acceso al chat `/help` y tutorial guiado de bienvenida relanzable por rol y modo (escritorio/movil).
- **Reportes de soporte (`support_reports`)**: envio manual desde el menu o automatico ante errores `5xx`/red desde el interceptor y error boundaries, adjuntando solo metadatos tecnicos (`endpoint`, `method`, `status`, `X-Request-ID`), con limite de 5/hora por usuario, aviso opcional a `SUPPORT_EMAIL` y gestion de estado (`nuevo` / `resuelto`) por el PA en `/admin/support-reports`.

## 12. Auditoria

- **Registro transaccional (`audit_logs`, `backend/src/audit/`)**: cada evento se escribe en la misma transaccion que el cambio de negocio (`record_audit`), recortando `reason` a 500 caracteres.
- **Consulta y purga**: acceso exclusivo para el PA (`/admin/audit-logs`, `GET /api/v2/admin/audit-logs`) con filtros por empresa, actor, usuario objetivo, accion y rango de fechas (`limit` de 1 a 200). Retencion indefinida sin purga automatica; el PA puede purgar registros anteriores a una fecha previa confirmacion del recuento, quedando la propia purga auditada.
- **Eventos cubiertos**: ciclo de vida y configuracion de empresas, membresias y tarifas, confirmaciones de limite de plan, suplantacion (inicio y fin), altas y verificaciones de correo, tokens de feed iCal, difusiones push, reseteo de 2FA, concesion de rol de PA y cambio de estado de reportes de soporte. No se auditan operaciones individuales de turnos (se conserva su `calculation_snapshot`, `R-AUD-27`).

## 13. Arquitectura y operacion

- **Backend**: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 + Redis 7. Logica organizada por contextos hexagonales en `backend/src/` (`access`, `assistant`, `audit`, `company`, `membership`, `module`, `push`, `shared`, `support`, `work_log`), routers unificados en `backend/routers/v2/` (`/api/v2/`, sin API v1 ni `crud.py`).
- **Frontend**: Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn/ui, TanStack Query, React Hook Form + Zod, FullCalendar MIT, Recharts, Vitest y Playwright.
- **Gateway y red**: Nginx (`gateway/`) enrutando `/` al frontend y `/api/` al backend, con calculo de IP real (`TRUSTED_PROXIES`), rate limit (`limit_req`) y cabeceras de seguridad.
- **Despliegue y copias de seguridad**: Docker Compose (`docker-compose.dev.yml` y `docker-compose.prod.yml`), pipelines GitHub Actions (`ci.yml`, `deploy-dev.yml`, `deploy-prod.yml`), registro en GHCR, orquestacion en Komodo, backup automatico `pg_dump -Fc` antes de cada migracion (`migrate_con_backup.sh`, ADR-0010) y copias diarias con `pgbackups` (`docs/operaciones/backups.md`).

---

## 14. Estado y limites

Hechos verificados en el codigo y en los ADRs a fecha de este documento:

- **Autenticacion, aislamiento y permisos**:
  - `load_company_facts` en `backend/routers/deps.py` mantiene en uso la cache Redis de 60 s (`backend/access_cache.py`, clave `access:<user>:<company>`) antes de consultar BD para evitar una consulta por peticion, con invalidacion en `company_repository.py` y `company_member_repository.py`, lectura directa de BD ante fallo o ausencia y sin cachear empresas inexistentes, por decision del responsable (ADR-0003, #397; P11 descartada/aplazada).
  - El aislamiento multiempresa depende de la capa de aplicacion; la RLS de PostgreSQL esta aplazada (ADR-0004, `O1`) y la columna `work_logs.company_id` sigue siendo `nullable=True` en `backend/models.py` aunque el esquema de entrada exige empresa.
  - La matriz centralizada de permisos (`require(Action.*)`) y la exposicion de acciones permitidas en `/me` estan pendientes de implementar (ADR-0005).
  - La suplantacion de solo lectura convive en codigo con el mecanismo legado `view_as` (ADR-0012).
  - El enum `CompanyRole` conserva el valor `admin` (normalizado a `manager` en `access_policy.py`) y la columna heredada `CompanyMember.settings` permanece en el modelo (`R-MEM-22`).
  - El rate limit por cuenta en `/api/v2/auth/verify-2fa` y `/api/v2/auth/refresh-token` esta pendiente (ADR-0011).
- **Turnos, tarifas y facturacion basica**:
  - Siguen abiertas algunas discrepancias menores documentadas en `docs/dominio/turno.md` (por ejemplo, tipos no definidos que caen en `hours` por defecto o respuesta `400` en lugar de `403` con membresia inactiva).
  - No existen arrastrar y soltar en el calendario, unidad de turno "libre", flujos de aceptacion o aprobacion de turnos, cierre de periodo ni cantidad editable por plus (`O18`, `O24`).
- **Planes, cobros e integracion con Odoo**:
  - De `docs/producto/cobros.md` solo esta implementada la fase 0 (asignacion de plan y meses activos por el PA, recuento de pico mensual, avisos de limite en Verde/Azul y tope en Roja, panel de consumo e informe mensual de uso).
  - No estan implementados: envio automatico de uso a Odoo, recepcion de webhooks de pago/impago desde Odoo, bloqueo automatico en solo lectura/suspension por impago, activacion o cambio de plan autonomo por parte del manager, alta comercial autonoma con prueba de 14 dias y pasarela tarjeta/Bizum/SEPA, ni cobro a particulares B2C (`O16`, `O29`, `O30`).
  - El modulo legado `billing` esta retirado del catalogo y de la interfaz (`R-MOD-04`), y la baja de una suscripcion es pasarla a `cancelled`, sin borrado fisico (`R-MOD-09`).
- **Limites de entrada y bloqueos** (`docs/dominio/acceso-entrada.md`):
  - El gateway rechaza con `413` un cuerpo de mas de 1 MB (`client_max_body_size` en `gateway/nginx.conf`).
  - Una respuesta `422` de validacion lleva como maximo 50 errores; omite `input` y `ctx` si superan unos 1024 caracteres o anidan mas de 20 niveles, y trunca `msg` y cada texto de `loc` a 500 caracteres y `loc` a 20 elementos (`backend/main.py`).
  - Una difusion con mas de 500 destinatarios en lista responde `422` (`RECIPIENTS_MAX` en `backend/routers/v2/notification_schemas.py`).
  - En la API sobre PostgreSQL, una peticion que espera un bloqueo mas de 5 s responde `503` con `Retry-After: 5` (`LOCK_TIMEOUT_MS` en `backend/database.py`, `operational_error_handler` en `backend/main.py`).
- **Contrato de errores**:
  - ADR-0014 fija el contrato unificado de errores entre backend, gateway y frontend, pero su implementacion esta pendiente: conviven `detail` de FastAPI, `useToast` junto a `sonner` en algunos modulos y respuestas HTML de Nginx en `429`, `502` y `504`.
- **Asistente, PWA y servicios externos**:
  - El asistente usa exclusivamente el CLI `claude` con token de suscripcion (`CLAUDE_CODE_OAUTH_TOKEN`), sin adaptador directo por API key, y su semaforo de concurrencia es por proceso `uvicorn`. Sin credencial responde `503`.
  - El service worker (`sw.js`) no almacena cache offline (solo gestiona Web Push); en iOS las notificaciones Web Push requieren instalar la PWA desde Safari.
  - Sin variables SMTP o Google OAuth configuradas, el envio de correos y el acceso con Google quedan inactivos sin impedir el uso del resto del portal.
- **Operacion y pruebas**:
  - Las pruebas E2E moviles de Playwright corren contra API mockeada y fuera del CI obligatorio (`docs/frontend/e2e-movil.md`).
  - La restauracion de copias de seguridad sobre la base viva de produccion no se ha ensayado directamente en produccion (solo sobre base temporal limpia, `docs/operaciones/backups.md`).
