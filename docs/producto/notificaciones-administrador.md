# Matriz de notificaciones push y correo para el administrador de plataforma

Estado: **Propuesta cerrada tras decisiones del responsable (2026-12-11, issue #402)**.

Documento de analisis y diseno previo a la implementacion de las notificaciones destinadas al administrador de plataforma (PA). El canal principal es Web Push; el correo electronico actua como respaldo operativo o canal paralelo en reportes de soporte.

Referencias relacionadas: [cobros.md](cobros.md) (fases e integracion Odoo `C5`), [../dominio/acceso.md](../dominio/acceso.md) (`R-ACC-26`, `R-ACC-37`, `R-ACC-84` a `R-ACC-93`), [../operaciones/tareas-manuales-release.md](../operaciones/tareas-manuales-release.md) (`SUPPORT_EMAIL`, claves VAPID y RSA).

Decisiones confirmadas por el responsable (2026-12-11, `#402`):

- **Pregunta 1 (registros rechazados o limitados):** avisar al PA de (a) correos de dominio desechable rechazados (422, `R-ACC-92`) y (b) respuestas 429 por limite de registro o reenvio (`R-ACC-90`), siempre agrupados por ventana y a partir de un umbral `N`. No se avisa de verificaciones fallidas sueltas (`R-ACC-85`), salvo que superen un umbral mayor que indique abuso.
- **Pregunta 2 (candidatos adicionales):** entran en la primera version como avisos operativos los fallos de entrega push por empresa y la cola de avisos acumulada. Quedan fuera por ahora impago, solo lectura o suspension notificados por Odoo (`C5` de [cobros.md](cobros.md)).

---

## 1. Contexto y estado actual verificado en el codigo

1. **El contexto `push` solo cubre empresas y miembros:**
   - `NotificationEvent` (`backend/src/push/domain/entities/notification_event.py`) y la tabla `notification_events` (`backend/models.py`) exigen `company_id` obligatorio (`NOT NULL`).
   - Los tipos actuales (`KINDS`) son `work_log_assigned`, `work_log_changed`, `work_log_cancelled`, `broadcast` y `work_log_reminder`.
   - `PushPreferences` (`backend/src/push/domain/entities/push_preferences.py`) y `push_preferences` (`backend/models.py`) tienen clave unica `(company_id, user_id)` y solo modelan `push_enabled`, `push_work_logs`, `push_broadcasts` y `quiet_hours`.
   - Los endpoints `GET/PUT /api/v2/companies/{company_id}/push-preferences/me` (`backend/routers/v2/push_preferences.py`) exigen `require_company`, por lo que el PA (que opera sin empresa activa ni membresias segun `R-ACC-26` y `R-ACC-37`) no tiene preferencias propias de avisos.
2. **Las suscripciones Web Push ya son de usuario:**
   - `push_subscriptions` (`backend/models.py`, `backend/routers/v2/push.py`) no depende de `company_id`.
   - El PA ya puede suscribir dispositivos y enviar avisos de prueba desde `/profile` (bloque "Mi cuenta", `PushSettings` en `frontend/src/app/(app)/profile/page.tsx`).
3. **Los reportes de soporte avisan a los PA por correo y push:**
   - `CreateSupportReportUseCase` (`backend/src/support/application/use_cases/create_support_report.py`) llama a `PlatformSupportNotifier` (`backend/src/support/infrastructure/platform_support_notifier.py`), que envia correo mediante `backend/email_utils.py:send_support_report_email` a los PA activos con `email_support_reports` no desactivado y a `SUPPORT_EMAIL`, sin duplicados, y encola el aviso push `pa_support_report_created`.
   - Si no hay ningun destinatario de correo, deja un warning en log y no envia correo; el aviso push se encola igualmente.
4. **El resto de eventos solo son consultables bajo demanda:**
   - Altas publicas, rechazos y limites viven en `audit_logs` (`/admin/audit-logs`, `backend/audit.py`) o en logs de backend/gateway.
   - El estado de entrega push por empresa solo se ve consultando `/admin/notifications` (`backend/src/push/infrastructure/notification_stats_repository.py`).
5. **Unico administrador de plataforma:**
   - Hoy solo existe un PA activo; por tanto, quedan descartadas las notificaciones por acciones realizadas por "otro PA" (concesion de rol PA, reseteo de 2FA, suplantacion, suspension/reactivacion o purga de auditoria).

---

## 2. Matriz de eventos de la primera version (v1)

| Tipo (`kind`) | Evento | Origen en el codigo | Canal | Agrupacion y umbral antirruido | Prioridad y silencio | Ruta destino (`url`) |
|---|---|---|---|---|---|---|
| `pa_support_report_created` | Nuevo reporte de soporte (`manual` o `error`) | `CreateSupportReportUseCase.execute` (`backend/src/support/application/use_cases/create_support_report.py`) | Push + correo en paralelo | 1 por evento (ya acotado por `RedisSupportRateLimiter`: 5/h por usuario en `backend/src/support/infrastructure/support_rate_limiter.py`) | P2 Alta (push respeta `quiet_hours`; correo inmediato) | `/admin/support-reports` |
| `pa_user_registered` | Nuevo registro publico (usuario y empresa autonoma) | `create_autonomous_account` en `backend/src/access/application/use_cases/auth/register_user.py` (invocado por `RegisterUserUseCase` con `source="public_register"` y `GoogleSignInUseCase` en `backend/src/access/application/use_cases/auth/google_sign_in.py` con `source="google"`, donde se audita `AuditAction.USER_REGISTERED`; no emite `company.created` y las altas manuales del PA en `CreateUserUseCase`/`CreateCompanyUseCase` no notifican; 1 aviso por alta, nunca 2) | Solo push | 1 por alta hasta 10 avisos en 60 min; si se supera, 1 resumen por ventana de 60 min | P3 Media (respeta `quiet_hours`) | `/admin/users` |
| `pa_register_disposable_blocked` | Rechazos de registro o reenvio por dominio desechable (422, `R-ACC-92`) | `RegisterIn` y `ResendVerificationIn` (`backend/routers/v2/auth_schemas.py`) -> `contracts.validate_not_disposable_email` (`backend/contracts.py`) -> `disposable_domains.is_disposable_email` (`backend/disposable_domains.py`) | Solo push | Ventana 15 min, umbral `N >= 5`, cooldown 60 min | P3 Media (respeta `quiet_hours`) | `/admin/audit-logs` |
| `pa_register_rate_limited` | Respuestas 429 por limite de registro o reenvio en backend (`R-ACC-90`) | `enforce_email_limit` (`backend/src/access/application/use_cases/auth/abuse_limits.py`) en `RegisterUserUseCase` y `ResendVerificationUseCase` -> `RedisRateLimiter.hit` (`backend/src/access/infrastructure/redis_rate_limiter.py`) | Solo push | Ventana 15 min, umbral `N >= 3`, cooldown 60 min | P3 Media (respeta `quiet_hours`) | `/admin/audit-logs` |
| `pa_verify_email_abuse` | Picos de verificacion de correo fallida (400, `R-ACC-85`) | `VerifyEmailUseCase.execute` (`backend/src/access/application/use_cases/auth/verify_email.py`) al lanzar `BadRequestException(MSG_INVALID_VERIFICATION_TOKEN)` | Solo push | Ventana 15 min, umbral alto `N >= 15` (fallos sueltos no notifican), cooldown 60 min | P3 Media (respeta `quiet_hours`) | `/admin/audit-logs` |
| `pa_verification_email_failed` | Fallo de envio del correo de verificacion o reenvio (`R-ACC-84`, `R-ACC-86`) | `RegisterUserUseCase.send_verification_email` y `ResendVerificationUseCase.send_verification_email` (`backend/email_utils.py:send_email_verification_email`) | Push + correo (si SMTP falla, el push se entrega igual) | Umbral `N >= 1` con cooldown de 30 min (agrupa fallos posteriores en la ventana) | P1 Critica (ignora `quiet_hours`) | `/admin/users` |
| `pa_redis_unavailable` | Redis caido o en backoff (`R-ACC-91`) | `RedisRateLimiter.hit` (`backend/src/access/infrastructure/redis_rate_limiter.py`, 503 + `_mark_down`) y comprobacion `redis_manager.ping()` (`backend/redis_config.py`) en `process_pending_notifications_job` | Push + correo | 1 aviso por transicion a caido (o 2 fallos seguidos de `ping` en 2 min), cooldown 30 min en BD/memoria (nunca en Redis) | P1 Critica (ignora `quiet_hours`) | `/admin/notifications` |
| `pa_company_push_failures` | Fallos repetidos de entrega push por empresa | Consulta agregada en `notification_events` (`company_id IS NOT NULL`, `status = 'fallido'`, ultimos 60 min; patron de `SqlAlchemyNotificationStatsRepository` en `backend/src/push/infrastructure/notification_stats_repository.py`), cada 5 min en `process_pending_notifications_job` (excluye 404/410, que deshabilitan la suscripcion; un evento queda `descartado` solo si no hay suscripcion activa) | Push + correo | Ventana 60 min por empresa: `>= 5` fallidos y tasa `>= 30 %` sobre `(enviado + fallido)`, o `>= 10` fallidos absolutos; cooldown 60 min por empresa | P2 Alta (push respeta `quiet_hours`; correo inmediato si activo) | `/admin/notifications` |
| `pa_notification_queue_backlog` | Cola de avisos push acumulada | Consulta sobre `notification_events` en `process_pending_notifications_job`: `status = 'pendiente'` y `COALESCE(deliver_after, created_at) <= now - 10 min` (excluye aplazados por `quiet_hours` con `deliver_after > now`) | Push + correo | Umbral: `>= 20` avisos vencidos o `>= 5` avisos con retraso `> 15 min`; cooldown 30 min | P1 Critica (ignora `quiet_hours`) | `/admin/notifications` |
| `pa_push_loop_failing` | Fallos repetidos del bucle de recordatorios y despachos | `process_pending_notifications_job` (`backend/src/push/infrastructure/background_tasks_queue.py`) cuando fallan `_generate_reminders_job` o `_list_due_ids_job` | Push + correo | `>= 3` ciclos consecutivos fallidos (3 min), cooldown 30 min; despacho directo sin depender de cola aplazada | P1 Critica (ignora `quiet_hours`) | `/admin/notifications` |

### 2.1. Payloads fijos sin datos sensibles

Siguiendo el criterio de `backend/src/push/domain/notification_policy.py`, ningun payload push ni el correo de alerta operativa incluyen correos electronicos, nombres de personas, importes, tarifas, tokens, direcciones IP, trazas ni texto libre introducido por el usuario (asunto o descripcion de soporte). Los textos son fijos por `kind` y apuntan a una ruta relativa fija del panel de administracion:

| `kind` | `title` fijo | `body` fijo | `url` |
|---|---|---|---|
| `pa_support_report_created` | `Nuevo reporte de soporte` | `Se ha registrado un nuevo reporte de soporte en la plataforma.` | `/admin/support-reports` |
| `pa_user_registered` | `Nuevo registro publico` | `Se ha registrado un nuevo usuario con empresa autonoma.` (o `Se han registrado {n} nuevos usuarios en la ultima hora.` en resumen) | `/admin/users` |
| `pa_register_disposable_blocked` | `Bloqueo de registro desechable` | `Se han rechazado {n} intentos de registro o reenvio con dominio desechable en los ultimos 15 minutos.` | `/admin/audit-logs` |
| `pa_register_rate_limited` | `Limite de registro alcanzado` | `Se han producido {n} bloqueos 429 por limite de registro o reenvio en los ultimos 15 minutos.` | `/admin/audit-logs` |
| `pa_verify_email_abuse` | `Intentos de verificacion fallidos` | `Se han detectado {n} intentos fallidos de verificacion de correo en los ultimos 15 minutos.` | `/admin/audit-logs` |
| `pa_verification_email_failed` | `Fallo enviando correo de verificacion` | `No se pudo enviar un correo de verificacion o reenvio. Revisa la configuracion SMTP.` | `/admin/users` |
| `pa_redis_unavailable` | `Redis no disponible` | `El servicio Redis no responde o esta en backoff; los limitadores de registro estan cerrando con 503.` | `/admin/notifications` |
| `pa_company_push_failures` | `Fallos de entrega push en empresa` | `Una empresa acumula {n} fallos de entrega push en la ultima hora.` | `/admin/notifications` |
| `pa_notification_queue_backlog` | `Cola de notificaciones acumulada` | `Hay {n} avisos push pendientes por encima del retraso esperado.` | `/admin/notifications` |
| `pa_push_loop_failing` | `Error en bucle de notificaciones` | `El bucle periodico de recordatorios y despachos push acumula fallos consecutivos.` | `/admin/notifications` |

Nota sobre el correo de soporte: el correo detallado actual (`send_support_report_email` en `backend/email_utils.py`, con asunto, descripcion, URL, navegador y detalle tecnico escapado en HTML) se mantiene como correo de soporte por ser una herramienta interna de diagnostico, no un push en dispositivo.

---

## 3. Catalogo de avisos operativos: detectables hoy frente a monitorizacion externa

Cierra la pregunta abierta 3 separando lo que el backend puede detectar de forma autonoma en v1 frente a lo que requiere monitorizacion externa o no aplica tecnicamente:

| Situacion operativa | Detectable en backend hoy (v1) | Estado en v1 | Motivo tecnico |
|---|---|---|---|
| Fallo de envio del correo de verificacion o reenvio | Si | **Incluido** (`pa_verification_email_failed`) | Excepcion capturada en `RegisterUserUseCase.send_verification_email` y `ResendVerificationUseCase.send_verification_email`. |
| Redis caido o en backoff (`503`) | Si | **Incluido** (`pa_redis_unavailable`) | Detectable en `RedisRateLimiter.hit` (`_mark_down`) y con `redis_manager.ping()` en el bucle periodico; el antirruido va en BD/memoria, nunca en Redis. |
| Fallos repetidos de entrega push por empresa | Si | **Incluido** (`pa_company_push_failures`) | Agregable desde `notification_events` (`status = 'fallido'`). |
| Cola de avisos push acumulada | Si | **Incluido** (`pa_notification_queue_backlog`) | Agregable desde `notification_events` (`status = 'pendiente'` vencido). |
| Fallos repetidos del bucle de recordatorios y despachos | Si | **Incluido** (`pa_push_loop_failing`) | Detectable en `process_pending_notifications_job` al capturar excepciones consecutivas. |
| Muerte silenciosa o caida total del proceso backend / `push_notifications_loop` | No | **Fuera (monitorizacion externa)** | Si el proceso muere o el bucle queda bloqueado, no puede emitir avisos por si mismo. Requiere exponer marca de vida en `GET /health` (`backend/main.py`) y vigilarla con sonda externa. |
| Claves VAPID o RSA "proximas a caducar" | No | **Fuera (no aplica)** | Ni las claves RSA PEM de JWT (`backend/jwt_keys.py`) ni las claves EC P-256 VAPID (`scripts/generate_vapid_keys.py`) tienen fecha de caducidad tecnica; ademas rotar VAPID invalida todas las suscripciones activas (`docs/operaciones/tareas-manuales-release.md`). Lo detectable hoy es ausencia/invalidez de VAPID en envio (visto en `pa_company_push_failures`) o error de arranque en RSA. |
| Respuestas 429 en Gateway Nginx (`register_zone` `R-ACC-93`, `auth_zone` `R-ACC-94`) | No | **Fuera (logs/metricas de gateway)** | Nginx (`gateway/nginx.conf`) rechaza antes de llegar a FastAPI; requiere recoleccion de logs o metricas externa. |
| Caida de PostgreSQL o picos globales de 5xx | No | **Fuera (monitorizacion externa)** | Sin BD no se persisten `notification_events`; corresponde a sonda externa sobre `/health` y logs de contenedor. |

---

## 4. Eventos descartados y diferidos

| Candidato | Decision | Motivo |
|---|---|---|
| Resumen semanal de actividad | **Descartado** | Excluido explicitamente en `#402`. |
| Acciones hechas por otro PA (concesion de PA, reset 2FA, impersonacion, suspension/reactivacion, purga de auditoria) | **Descartado** | Solo hay un PA activo; no aporta valor notificarse a si mismo. |
| Cambios de plan, meses activos o modulos | **Descartado en v1** | Hoy solo los ejecuta el propio PA desde `/admin/...`. Reevaluar en Fase 3 de [cobros.md](cobros.md) (`C8`), cuando el manager active/desactive meses. |
| Desactivacion de usuarios por PA (`SetUserStatusUseCase`), borrado de empresas (`DeleteCompanyUseCase`) y bajas rutinarias de miembros (`member.deactivated`) | **Descartado** | Operaciones rutinarias o ejecutadas por el propio PA; quedan en `audit_logs`. |
| Impago, solo lectura o suspension notificados por Odoo (`C5`) | **Diferido (fuera de v1)** | Descartado para v1 por el responsable (2026-12-11) y dependiente de Fase 2 de [cobros.md](cobros.md). |
| Empresa que supera el limite de su plan (`member.over_limit_confirmed`) | **Diferido** | No incluido en v1; ya auditable en `/admin/audit-logs` y visible en `/admin/usage-report`. |
| Verificaciones de correo fallidas sueltas (`R-ACC-85`) | **Descartado** | El responsable confirmo (2026-12-11) que fallos aislados no notifican; solo el pico de abuso (`pa_verify_email_abuse`, `N >= 15`). |

---

## 5. Cierre de preguntas abiertas (1 a 5)

| # | Pregunta de la issue `#402` | Decision cerrada | Donde queda fijada |
|---|---|---|---|
| 1 | Registros "no bloqueados exactamente": desechables, 429, verificaciones fallidas y umbral `N` | Se avisa de dominios desechables (422, `R-ACC-92`) con `N >= 5` en 15 min y de limites 429 (`R-ACC-90`) con `N >= 3` en 15 min; verificaciones fallidas sueltas no notifican, solo picos `N >= 15` en 15 min (`pa_verify_email_abuse`). | Comentario del responsable (2026-12-11) y seccion 2. |
| 2 | Candidatos adicionales (fallos push por empresa, cola acumulada, Odoo `C5`, limites, planes, bajas) | Entran en v1 los fallos de entrega push por empresa y la cola de avisos acumulada; quedan fuera Odoo `C5` y el resto de candidatos. | Comentario del responsable (2026-12-11), secciones 2 y 4. |
| 3 | Catalogo exacto de avisos operativos y cuales son detectables hoy | Cerrados 5 avisos detectables hoy en backend (`pa_verification_email_failed`, `pa_redis_unavailable`, `pa_company_push_failures`, `pa_notification_queue_backlog`, `pa_push_loop_failing`) y separados los que requieren sonda o logs externos. | Seccion 3. |
| 4 | `SUPPORT_EMAIL`: buzon unico frente a envio a los PA segun preferencias | Los destinatarios son los usuarios activos con `users.role = 'admin'` segun sus preferencias (`email_support_reports`, `email_operational_alerts`). En soporte, el correo detallado se mantiene en paralelo al push. `SUPPORT_EMAIL` pasa a ser respaldo opcional si ningun PA tiene correo de soporte activo o si se configura un buzon compartido adicional. | Seccion 6. |
| 5 | Varios dispositivos suscritos del PA: todos o solo el ultimo activo | Se avisa a **todos** los dispositivos con suscripcion activa del PA (`list_active_by_user`), reutilizando `DispatchNotificationUseCase` y `SendTestPushUseCase`, con deshabilitacion automatica ante respuestas `404`/`410`. | Seccion 6. |

---

## 6. Diseno tecnico y reutilizacion sobre `backend/src/push`

1. **Destinatarios dinamicos:**
   - Se consultan los usuarios con `users.role == 'admin'` e `is_active == True` en el momento de encolar el evento.
   - No se depende de una direccion fija en entorno para decidir destinatarios; `SUPPORT_EMAIL` queda como respaldo opcional en reportes de soporte cuando ningun PA tenga `email_support_reports = True` (o si se quiere mantener copia en un buzon externo).
2. **Soporte de eventos de plataforma en `notification_events`:**
   - Hacer `company_id` nullable en `notification_events` (`NULL` para avisos del PA) y `NotificationEvent.company_id: str | None`.
   - `SqlAlchemyNotificationStatsRepository` (`backend/src/push/infrastructure/notification_stats_repository.py`) filtra siempre por `company_id == <uuid>`, por lo que los avisos con `company_id IS NULL` no contaminan los contadores por empresa.
3. **Preferencias del PA (`admin_notification_preferences` frente a `push_preferences`):**
   - `push_preferences` tiene `company_id NOT NULL` y una restriccion unica `(company_id, user_id)`. Usar `company_id = NULL` en esa misma tabla diverge entre PostgreSQL (donde multiples `NULL` no colisionan en `UNIQUE` salvo indice parcial/nulls-not-distinct) y SQLite en tests, y mezclaria campos de empresa (`push_work_logs`, `push_broadcasts`) con categorias del PA.
   - **Decision recomendada:** crear la tabla dedicada `admin_notification_preferences` (PK `user_id` FK a `users.id ON DELETE CASCADE`) dentro del mismo contexto `backend/src/push`, reutilizando `validate_quiet_hours` y `quiet_window_end` de `backend/src/push/domain/notification_policy.py`.
   - Campos de `admin_notification_preferences`:
     - `push_enabled: bool` (por defecto `False`, opt-in en `/profile` coherente con `#99`).
     - `push_support_reports: bool` (por defecto `True`).
     - `push_registrations: bool` (por defecto `True`, cubre `pa_user_registered` y bloqueos/abusos de registro y verificacion).
     - `push_operational_alerts: bool` (por defecto `True`).
     - `email_support_reports: bool` (por defecto `True`, evita regresiones frente a `SUPPORT_EMAIL` al migrar).
     - `email_operational_alerts: bool` (por defecto `True`).
     - `quiet_hours: JSONB | None` (por defecto `None`).
     - `consent_at`, `consent_revoked_at`, `updated_at`.
   - Endpoints nuevos: `GET` y `PUT /api/v2/admin/notification-preferences/me` (`require_platform_admin`, bloqueando escritura en suplantacion/solo lectura).
   - Interfaz en `/profile`: bajo el bloque "Mi cuenta" (junto a `PushSettings`), visible solo cuando `user.role === "admin"`, reutilizando el mismo patron de formulario y horas de silencio de `PushPreferences`.
4. **Emision no bloqueante y despacho:**
   - Nuevo caso de uso `EnqueuePlatformAdminNotificationUseCase` en `backend/src/push/application/use_cases/`, con el mismo contrato de seguridad que `EnqueueWorkLogNotificationsUseCase`: nunca propaga excepciones a la operacion origen, confirma los `NotificationEvent` en `pendiente` y los encola en `BackgroundTasksQueue`.
   - En `DispatchNotificationUseCase` (`backend/src/push/application/use_cases/dispatch_notification.py`):
     - Cuando `event.company_id is None`, lee `admin_notification_preferences` en lugar de `push_preferences` de empresa.
     - Para `P1` (`pa_verification_email_failed`, `pa_redis_unavailable`, `pa_notification_queue_backlog`, `pa_push_loop_failing`) ignora `quiet_hours`.
     - Para avisos `push_and_email`: en `pa_support_report_created` el correo detallado sigue enviandose en paralelo (independiente de si el push tuvo exito o no); en alertas operativas el correo se envia si `email_operational_alerts = True` y no se pudo entregar por push (o siempre en `P1` si `email_operational_alerts = True`, sin depender de `email_fallback` de empresa).
     - Extraer la politica del PA a `backend/src/push/domain/admin_notification_policy.py` para respetar los limites de `ADR-0007` (maximo 300 lineas por fichero y 120 lineas por `*UseCase`, `backend/tests/test_limites_de_lineas.py`).
   - En `EmailBackupSender` (`backend/src/push/infrastructure/backup_email_sender.py`) y `email_utils.send_work_log_notification_email` (`backend/email_utils.py`): parametrizar el texto del boton de accion para que los avisos del PA muestren `"Ver en el panel"` en lugar de `"Ver turnos"`.
5. **Antirruido y ajuste en `R-ACC-92`:**
   - Eventos de abuso de registro/verificacion (`pa_register_disposable_blocked`, `pa_register_rate_limited`, `pa_verify_email_abuse`): contador en ventana de 15 min y clave de cooldown de 60 min en Redis (fail-open si Redis cae).
   - Nota tecnica para Fase 2: hoy `R-ACC-92` (dominio desechable) valida en Pydantic dentro de `RegisterIn` y `ResendVerificationIn` (`backend/routers/v2/auth_schemas.py`), antes de entrar en `RegisterUserUseCase` y `ResendVerificationUseCase`. Para contar los rechazos 422 de forma limpia en el caso de uso (manteniendo el 422 sin consumir cuota `R-ACC-90`), conviene invocar `validate_not_disposable_email` al inicio del caso de uso antes de `enforce_email_limit` (o capturar el rechazo en un hook comun de entrada).
   - `pa_redis_unavailable` y comprobaciones periodicas de `process_pending_notifications_job` (`pa_company_push_failures`, `pa_notification_queue_backlog`, `pa_push_loop_failing`): el cooldown se comprueba consultando el ultimo evento de ese `kind` en `notification_events` (PostgreSQL), sin depender de Redis.

---

## 7. Fases e issues de implementacion propuestas

Decision del responsable (2026-12-12): estas issues quedan como propuestas y se crean en Backlog tras revisar y fusionar `#402` (no se crean en esta entrega), igual que en `#406`. Orden de ejecucion recomendado: Fase 1 -> Fase 2 (en paralelo `I-03` e `I-04`) -> Fase 3 -> Fase 4.

| ID | Fase | Titulo propuesto | Tipo / Area | Dependencias | Ficheros probables y criterios clave |
|---|---|---|---|---|---|
| `I-01` | Fase 1 | `feat(push): infraestructura backend y preferencias de notificaciones para el administrador de plataforma` | `tipo/feat`, `area/backend`, `area/dominio` | Ninguna | Migracion Alembic (`notification_events.company_id` nullable + `admin_notification_preferences`), `models.py`, `admin_notification_policy.py`, `EnqueuePlatformAdminNotificationUseCase`, adaptacion de `DispatchNotificationUseCase` y `EmailBackupSender`, router `/api/v2/admin/notification-preferences/me`, tests unitarios y de migracion. |
| `I-02` | Fase 1 | `feat(frontend): preferencias de notificaciones push y correo del PA en perfil` | `tipo/feat`, `area/frontend` | `I-01` | Cliente `/api/v2/admin/notification-preferences/me`, bloque en `frontend/src/app/(app)/profile/page.tsx` bajo "Mi cuenta" solo para `role === "admin"`, validacion de `quiet_hours`, tests en vitest. |
| `I-03` | Fase 2 | `feat(push): notificar al PA por nuevos reportes de soporte y altas publicas` | `tipo/feat`, `area/backend` | `I-01` | `CreateSupportReportUseCase`, `PlatformSupportNotifier`/`email_utils.py` (destinatarios PA activos con `email_support_reports` y respaldo opcional `SUPPORT_EMAIL`), `create_autonomous_account` en `register_user.py` (1 aviso para registro por correo y Google, resumen si supera 10/h), tests. |
| `I-04` | Fase 2 | `feat(push): avisos agrupados al PA por dominios desechables, limites 429 y picos de verificacion fallida` | `tipo/feat`, `area/backend` | `I-01` | `RegisterUserUseCase`, `ResendVerificationUseCase`, `VerifyEmailUseCase`, `auth_schemas.py` (`R-ACC-92` antes de `R-ACC-90`), contadores/cooldown en Redis (15 min / 60 min), tests con umbrales `N >= 5`, `N >= 3` y `N >= 15`. |
| `I-05` | Fase 3 | `feat(push): avisos operativos del sistema al PA (SMTP, Redis, fallos por empresa, cola y bucle)` | `tipo/feat`, `area/backend` | `I-01` | `send_verification_email`, `RedisRateLimiter.hit`, `process_pending_notifications_job` (`ping` Redis, fallos push por empresa en 60 min, cola vencida > 10/15 min, 3 fallos seguidos del bucle), bypass de `quiet_hours` en P1, cooldown en BD, tests. |
| `I-06` | Fase 4 (seguimiento) | `feat(ops): marca de vida del bucle push en /health y futuras alertas de cobros Odoo (C5)` | `tipo/feat`, `area/backend`, `area/infra` | `I-05` y Fase 2 de `cobros.md` | Ultimo latido de `push_notifications_loop` expuesto en `GET /health` para sonda externa; enlace futuro con webhooks de impago/suspension de Odoo (`C5`) cuando exista integracion. |
