# Contexto push (suscripciones Web Push y avisos de turno)

Responsabilidad: guardar las suscripciones Web Push de cada usuario (un endpoint por navegador o
dispositivo), darlas de baja, y enviar notificaciones de prueba a las suscripciones activas
(issue #96, Web Push F1). Avisos de turno (issue #97, F2): al crear, editar o anular un turno se
encolan avisos al trabajador afectado, se despachan fuera de la peticion y, sin suscripcion, pueden
salir por email de respaldo.

Estructura (suscripciones, issue #96):

- `domain/entities/push_subscription.py`: `PushSubscription` (dataclass, ids en texto) y
  `validate_push_endpoint` (https, host de servicio permitido, sin IP).
- `domain/ports/push_subscription_repository_port.py`: `PushSubscriptionRepositoryPort`
  (`upsert`, `list_by_user`, `list_active_by_user`, `delete_owned`, `mark_success`, `mark_disabled`).
- `domain/ports/push_sender_port.py`: `PushSenderPort` (`send`), `PushSendError` y
  `PushSubscriptionGoneError` (404/410 del servicio push, subclase de `PushSendError`).
- `application/use_cases/subscribe_push.py`: `SubscribePushUseCase`.
- `application/use_cases/unsubscribe_push.py`: `UnsubscribePushUseCase`.
- `application/use_cases/list_push_subscriptions.py`: `ListPushSubscriptionsUseCase`.
- `application/use_cases/send_test_push.py`: `SendTestPushUseCase` y el payload fijo `TEST_PAYLOAD`.
- `infrastructure/push_subscription_repository.py`: `SqlAlchemyPushSubscriptionRepository`.
- `infrastructure/webpush_sender.py`: `WebPushSender` (pywebpush en un hilo con `asyncio.to_thread`).

Estructura (avisos de turno, issue #97):

- `domain/entities/notification_event.py`: `NotificationEvent` (dataclass) y constantes de `kind`
  (`work_log_assigned`, `work_log_changed`, `work_log_cancelled`, `broadcast`) y de `status`
  (`pendiente`, `enviado`, `fallido`, `descartado`).
- `domain/entities/company_notification_settings.py`: `CompanyNotificationSettings` (dataclass).
- `domain/notification_policy.py`: `MAX_ATTEMPTS`, `RETENTION_DAYS`, `CLEANUP_BATCH_SIZE`,
  `ALLOWED_TEMPLATE_VARIABLES`, `DEFAULT_TEMPLATES`, `validate_templates` y `render_template`.
- `domain/ports/`: `NotificationEventRepositoryPort`, `NotificationSettingsRepositoryPort`,
  `NotificationQueuePort` (`enqueue`, sincrono) y `BackupEmailPort` (`send_notification`).
- `application/use_cases/enqueue_work_log_notifications.py`: `EnqueueWorkLogNotificationsUseCase`
  (crea los avisos, los confirma y los encola). Nunca propaga excepciones.
- `application/use_cases/dispatch_notification.py`: `DispatchNotificationUseCase` (envio con
  reintentos, 404/410, email de respaldo y retencion).
- `application/use_cases/get_notification_settings.py` y `save_notification_settings.py`:
  lectura y escritura de ajustes; la escritura audita `notification_settings.updated` en la misma
  transaccion.
- `infrastructure/background_tasks_queue.py`: `BackgroundTasksQueue` (encola en `BackgroundTasks`) y
  `dispatch_notifications_job`, que abre su propia sesion de BD.
- `infrastructure/notification_event_repository.py`, `notification_settings_repository.py`,
  `backup_email_sender.py` (`EmailBackupSender`, usa `email_utils`).
- Fabricas: `backend/routers/v2/push_deps.py`. Router de ajustes:
  `backend/routers/v2/notification_settings.py` (`GET` y `PUT /v2/companies/{company_id}/notification-settings`).
  El enganche a turnos esta en `backend/routers/v2/work_logs.py`.

Reglas de avisos de turno:

- Modo: `automatico` o `manual`. Sin fila de ajustes la empresa es manual y no se genera ningun aviso.
- No se avisa si actua el propio destinatario, si la accion es en modo "ver como" (R-ACC-47), ni si la
  empresa esta suspendida salvo que actue el PA (R-ACC-19). El `company_id` del aviso es el del turno.
- El texto sale solo de la plantilla con `{empresa}`, `{tipo}`, `{fecha_inicio}` y `{fecha_fin}`. Las
  plantillas con variables fuera de la lista, importes, tarifas o moneda responden 422. Nunca se incluyen
  importes, tarifas, nombres de personas ni la descripcion del turno. La `url` es una ruta relativa fija.
- El alta no espera al envio: el caso de uso confirma los avisos en `pendiente` y los pasa a la cola.
- Un 404/410 deshabilita esa suscripcion sin reintento. Otro fallo reintenta hasta `MAX_ATTEMPTS` y el
  aviso acaba `fallido`. Un envio correcto deja `enviado` con `sent_at`.
- Sin suscripcion activa: si el ajuste `email_fallback` esta activo y el kind es `work_log_assigned` o
  `work_log_cancelled`, se envia email de respaldo; en otro caso el aviso queda `descartado`.
- Retencion: cada despacho borra, como mucho `CLEANUP_BATCH_SIZE`, los avisos de mas de `RETENTION_DAYS` dias.
- Estados finales (#531): todo aviso pendiente acaba `enviado`, `fallido` o `descartado`. Aplica tambien a
  los avisos al PA.
- Huerfanos (#531): un aviso pendiente sin `deliver_after` lo despacha el alta y, si no sale, el bucle periodico lo
  reintenta solo cuando lleva mas de `ORPHAN_GRACE_MINUTES` (10) min creado. Con mas de `ORPHAN_MAX_AGE_HOURS` (24) h
  sin `deliver_after` se descarta sin enviar, ni push ni email.
- Aislamiento (#531): una excepcion al despachar un aviso hace `rollback()`, deja ese aviso `fallido` y no afecta al
  resto del lote. Si falla la lectura del aviso, no se marca.
- Limitaciones (#531): si el proceso se corta entre el envio y `mark_status`, o si `mark_status` falla, el aviso puede
  duplicarse o quedar `fallido` con un push o correo ya enviado. Una tarea de fondo que tarde mas de 10 min puede
  solaparse con el bucle y despachar el mismo aviso dos veces.

Difusiones del manager (issue #98, F3):

- `application/use_cases/broadcast_notification.py`: `BroadcastNotificationUseCase`. Crea un aviso `broadcast`
  por destinatario (`all` = miembros activos, o una lista de `user_id`), audita `notification.broadcast` en la
  misma transaccion (actor, empresa y numero de destinatarios, sin texto) y encola con `NotificationQueuePort`.
- `domain/ports/broadcast_ports.py`: `BroadcastRecipientsPort`, `BroadcastRateLimiterPort` y `PushModuleGuardPort`.
  Adaptadores en `infrastructure/broadcast_adapters.py`: `RedisBroadcastRateLimiter` (clave
  `push_broadcast:rate:<empresa>`, ventana de 1 hora, fail-open si Redis no responde), `SqlAlchemyBroadcastRecipients`
  y `SqlAlchemyPushModuleGuard`.
- Endpoint: `backend/routers/v2/notifications.py`, `POST /v2/companies/{company_id}/notifications/broadcast`
  (202 `{event_count}`). Esquemas en `routers/v2/notification_schemas.py`; fabricas en `routers/v2/push_deps.py`.

Reglas de difusiones:

- Solo manager de la empresa y PA actuando (`require_company(ROLE_MANAGER, module="push_notifications")`). Worker,
  manager de otra empresa, empresa suspendida (no PA) y "ver como" (tambien PA) responden 403. Sin el modulo, 403.
- Un destinatario que no es miembro activo de la empresa responde 422 y no se crea nada.
- `title` (max. 80) y `body` (max. 240). `url` opcional: solo ruta relativa del propio sitio (empieza por "/", no
  por "//", sin esquema ni host); por defecto `BROADCAST_URL` (`/dashboard`). Valores en
  `domain/notification_policy.py`.
- Los avisos de turno (`WORK_LOG_NOTIFICATION_URL`) abren `/list`, pagina que sirve a trabajador y a manager. Los avisos
  ya encolados con la ruta antigua `/worker/work-logs` (issue #456, 404) los redirige a `/list` el frontend.
- Limite de 10 difusiones por empresa y hora (`BROADCAST_LIMIT_PER_HOUR`). El exceso responde 429
  (`RateLimitExceededException`). Las difusiones rechazadas no consumen cuota.
- La guardia de modulo de los avisos de turno (`EnqueueWorkLogNotificationsUseCase`) exige el modulo vigente de la
  empresa, tambien para el PA. La activacion del modulo es de la migracion `5a8e2c1f9d07`, `CreateCompanyUseCase` y
  `seed.py` (ver `docs/dominio/modulo.md`, R-MOD-17).

## Reglas (suscripciones)

- Endpoint: `https`, host exacto en `fcm.googleapis.com`, `updates.push.services.mozilla.com`,
  `web.push.apple.com`, o subdominio de `push.apple.com` / `notify.windows.com`. Las IP no se
  admiten. Fuera de estas reglas, `ValidationDomainException` (422).
- Alta repetida: el upsert es por `endpoint`. Reasigna el `user_id`, limpia `disabled_at` y
  conserva el id. Nunca se duplica la fila.
- `user_id` sale siempre del token, nunca del cuerpo de la peticion. Las suscripciones son de
  usuario, no de empresa: no se usa `require_company`.
- Baja: una suscripcion ajena o inexistente se trata como no encontrada (`EntityNotFoundException`,
  404). No se revela si el id existe.
- Listado: no expone `p256dh` ni `auth`.
- Envio de prueba: solo a las suscripciones activas del usuario, con `TEST_PAYLOAD` (sin datos
  personales). Un 404/410 deshabilita la suscripcion (`disabled_at`). Otro fallo cuenta como
  fallido sin deshabilitar. Un envio correcto registra `last_success_at`.
- Claves VAPID: `VAPID_PUBLIC_KEY` (la expone `GET /v2/push/vapid-public-key`), `VAPID_PRIVATE_KEY` y
  `VAPID_SUBJECT` (solo las lee `WebPushSender`, del entorno). La privada nunca se imprime ni se
  registra. Se generan una vez con `scripts/generate_vapid_keys.py`; rotarlas invalida las
  suscripciones existentes.

Contadores de entrega (issue #100):

- `application/use_cases/get_notification_stats.py`: `GetNotificationStatsUseCase`. Puerto
  `domain/ports/notification_stats_port.py` (`NotificationStatsPort`, solo agregados) y adaptador
  `infrastructure/notification_stats_repository.py`.
- Endpoint: `backend/routers/v2/admin/notification_stats.py`,
  `GET /v2/admin/companies/{company_id}/notification-stats?from=YYYY-MM-DD&to=YYYY-MM-DD`. Solo PA fuera de
  "ver como" (`require_platform_admin`); manager y worker reciben 403. Esquemas en
  `routers/v2/notification_stats_schemas.py`; fabricas en `routers/v2/push_deps.py`.
- Periodo: fechas UTC inclusivas; eventos con `created_at` en [from 00:00 UTC, to + 1 dia 00:00 UTC). Sin fechas,
  los ultimos 30 dias. `from > to` o rango de mas de `RETENTION_DAYS` (90 dias, inclusivos) responden 422; empresa
  inexistente, 404.
- Respuesta: `sent`, `failed`, `discarded`, `pending` por estado; `by_kind` con `sent` y `failed` para cada kind de
  `KINDS`; `subscriptions.active` (sin `disabled_at`) y `subscriptions.disabled` (`disabled_at` dentro del periodo),
  solo de miembros activos de la empresa. Sin title, body, endpoint, p256dh ni auth.
- Los avisos de plataforma (`company_id` NULL, issue #467) no entran en estos contadores: todas las consultas filtran
  por `company_id`.

Avisos al administrador de plataforma (issue #467, base; los avisos concretos llegan en issues posteriores):

- `domain/entities/notification_event.py`: `company_id` opcional (None = aviso de plataforma) y los kinds `pa_*`
  en `PA_KINDS` (separados de `KINDS`, que siguen siendo los de empresa).
- `domain/entities/admin_notification_preferences.py`: `AdminNotificationPreferences` (tabla
  `admin_notification_preferences`, PK `user_id`). Sin fila: push apagado; categorias y correo activos.
- `domain/admin_notification_policy.py`: textos fijos por kind (`ADMIN_PAYLOADS`, sin datos personales ni texto libre;
  solo admiten un numero `{n}`), prioridades P1/P2/P3, categorias (`push_support_reports`, `push_registrations`,
  `push_operational_alerts`), `admin_push_allowed`, `admin_email_wanted` e `ignores_quiet_hours` (solo P1) y
  `ADMIN_EMAIL_ACTION_LABEL` ("Ver en el panel").
- `domain/ports/`: `AdminNotificationPreferencesRepositoryPort` y `PlatformAdminRecipientsPort`.
- `application/use_cases/enqueue_platform_admin_notification.py`: `EnqueuePlatformAdminNotificationUseCase`. Resuelve
  los destinatarios al encolar (`users.role = admin` e `is_active`), confirma un aviso `pendiente` por PA y lo encola.
  Nunca propaga excepciones.
- `application/use_cases/dispatch_admin_notification.py`: `AdminNotificationDispatcher`, al que delega
  `DispatchNotificationUseCase` cuando `company_id` es None. Lee `admin_notification_preferences` (nunca
  `push_preferences` ni los ajustes de empresa), envia a todos los dispositivos activos del PA, respeta las horas de
  silencio salvo en P1 y manda correo en alertas operativas si `email_operational_alerts` esta activo (P1 siempre; P2
  solo si el push no llego). El correo de soporte detallado no sale de aqui.
- `application/use_cases/get_admin_notification_preferences.py` y `save_admin_notification_preferences.py`: lectura
  (sin fila, valores por defecto) y escritura con las mismas reglas de consentimiento y horas de silencio que
  `push_preferences`.
- Infraestructura: `admin_notification_preferences_repository.py`, `platform_admin_recipients.py`; `EmailBackupSender`
  y `email_utils.send_work_log_notification_email` reciben el texto del boton (`action_label`, por defecto "Ver turnos").
- Endpoint: `backend/routers/v2/admin/notification_preferences.py`, `GET` y `PUT /v2/admin/notification-preferences/me`
  (`require_platform_admin`; 403 en "ver como", suplantacion, manager y worker). Regla R-ACC-105.

Altas publicas (issue #469):

- `domain/registration_burst_policy.py`: `BURST_LIMIT` (10) y `BURST_WINDOW` (60 min), y `decide_registration_notice`.
  Hasta 10 altas en la ventana, aviso individual; por encima, un unico resumen por ventana.
- `domain/ports/registration_activity_port.py` y `infrastructure/registration_activity.py`
  (`SqlAlchemyRegistrationActivity`): cuentan `user.registered` de la auditoria y detectan el resumen ya enviado.
- `application/use_cases/notify_public_registration.py`: `NotifyPublicRegistrationUseCase`. Encola como mucho un
  `pa_user_registered`. Lo invoca `PushPublicRegistrationNotifier` (contexto access) tras el commit del alta.

Avisos de abuso de registro (issue #470):

- `domain/registration_abuse_policy.py`: `ABUSE_WINDOW_SECONDS` (900, 15 min), `ABUSE_COOLDOWN_SECONDS` (3600, 60 min)
  y `ABUSE_THRESHOLDS`: 5 intentos con dominio desechable (`pa_register_disposable_blocked`, R-ACC-92), 3 respuestas
  429 por limite de correo (`pa_register_rate_limited`, R-ACC-90) y 15 verificaciones fallidas
  (`pa_verify_email_abuse`, R-ACC-85).
- `domain/ports/abuse_counter_port.py`: `AbuseCounterPort`. Adaptador `infrastructure/abuse_counter.py`:
  `RedisAbuseCounter` cuenta por tipo en una ventana y, al alcanzar el umbral, toma un cooldown en Redis
  (`nx`, 60 min) para no repetir el aviso. Fail-open: si Redis no responde, no avisa y no lanza.
- `application/use_cases/notify_registration_abuse.py`: `NotifyRegistrationAbuseUseCase`. Cuenta el evento, comprueba
  el umbral y el cooldown, y encola un unico `pa_*` por ventana. Nunca propaga excepciones.
- `infrastructure/background_tasks_queue.py`: `DetachedNotificationQueue` despacha con `asyncio.create_task` en lugar de
  `BackgroundTasks`, porque FastAPI descarta las tareas de fondo cuando la respuesta es de error (422, 429, 400) y
  estos avisos se generan justo en esas respuestas. Debe llamarse dentro del bucle de eventos en ejecucion.
- Puerto consumido desde access: `RegistrationAbuseSignalPort` (ver `backend/src/access/README.md`), adaptado por
  `PushRegistrationAbuseSignal`.

## Puertos

- Expone: `POST/GET /v2/push/subscriptions`, `DELETE /v2/push/subscriptions/{id}`,
  `POST /v2/push/test` y `GET /v2/push/vapid-public-key` (`backend/routers/v2/push.py`), con las
  dependencias de `backend/routers/v2/deps.py` (sección push).
- Consume: `commit_or_rollback` (shared), `models.PushSubscription` y `pywebpush`.
