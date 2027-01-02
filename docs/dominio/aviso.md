# Aviso

Prefijo: `R-AVI`. Tablas: `push_subscriptions`, `push_preferences`, `company_notification_settings`, `notification_events`. Modelos: `PushSubscription`, `PushPreferences`, `CompanyNotificationSettings`, `NotificationEvent` (`backend/models.py`).
Entidades de dominio: `backend/src/push/domain/entities/`.

Un aviso es una notificacion Web Push (o su correo de respaldo) dirigida a un usuario. Este fichero recoge las suscripciones, las preferencias, los ajustes de empresa, los avisos de turno, los recordatorios, las difusiones y el despacho. Los avisos al administrador de plataforma (PA) y las alertas operativas estan en [aviso-plataforma.md](aviso-plataforma.md), con numeracion compartida. Los limites de entrada estan en [acceso-entrada.md](acceso-entrada.md).

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `push_subscriptions.user_id` | UUID | Si | Usuario propietario; la suscripcion no pertenece a ninguna empresa |
| `push_subscriptions.endpoint` | texto | Si | Unico; host de servicio push permitido (R-AVI-01) |
| `push_subscriptions.p256dh`, `auth` | texto | Si | Claves del navegador; no salen en el listado |
| `push_subscriptions.disabled_at`, `last_success_at` | fecha y hora | No | Baja por 404/410 y ultimo envio correcto |
| `push_preferences.company_id`, `user_id` | UUID | Si | Una fila por usuario y empresa |
| `push_preferences.push_enabled` | booleano | Si | Por defecto falso |
| `push_preferences.push_work_logs`, `push_broadcasts` | booleano | Si | Por defecto verdadero |
| `push_preferences.quiet_hours` | JSONB | No | `{start, end, timezone}` |
| `push_preferences.consent_at`, `consent_revoked_at` | fecha y hora | No | Ultimo consentimiento y ultima baja |
| `company_notification_settings.mode` | texto | Si | `automatico` o `manual` (por defecto) |
| `company_notification_settings.email_fallback` | booleano | Si | Por defecto falso |
| `company_notification_settings.templates` | JSONB | Si | Titulo y cuerpo de alta, cambio y anulacion |
| `notification_events.company_id` | UUID | No | Vacio en los avisos al PA |
| `notification_events.kind` | texto | Si | `work_log_assigned`, `work_log_changed`, `work_log_cancelled`, `work_log_reminder`, `broadcast` o `pa_*` |
| `notification_events.status` | texto | Si | `pendiente`, `enviado`, `fallido` o `descartado` |
| `notification_events.deliver_after`, `expires_at` | fecha y hora | No | Aplazamiento y caducidad |

## Reglas

### Suscripciones

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-01 | Dar de alta un endpoint que no sea `https` en el puerto 443, sin credenciales, y con host `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com` o subdominio de `push.apple.com` o `notify.windows.com` responde 422 | Confirmar | #96, README push | `backend/src/push/domain/entities/push_subscription.py:validate_push_endpoint` |
| R-AVI-02 | El usuario de una suscripcion sale siempre del token, nunca del cuerpo de la peticion, y no se exige empresa activa | Confirmar | #96, README push | `backend/routers/v2/push.py:create_push_subscription` |
| R-AVI-03 | Repetir el alta de un endpoint ya registrado actualiza la misma fila: la asigna al usuario actual, conserva el id y la reactiva | Confirmar | #96, README push | `backend/src/push/infrastructure/push_subscription_repository.py:SqlAlchemyPushSubscriptionRepository.upsert` |
| R-AVI-04 | El listado de suscripciones devuelve solo las del usuario, sin `p256dh` ni `auth` | Confirmar | #96, README push | `backend/routers/v2/push.py:list_push_subscriptions` |
| R-AVI-05 | Borrar una suscripcion ajena o inexistente responde 404 | Confirmar | #96, README push | `backend/src/push/application/use_cases/unsubscribe_push.py:UnsubscribePushUseCase` |
| R-AVI-06 | El envio de prueba va solo a las suscripciones activas del usuario, con un texto fijo sin datos personales | Confirmar | #96, README push | `backend/src/push/application/use_cases/send_test_push.py:TEST_PAYLOAD` |
| R-AVI-07 | Un 404 o 410 del servicio push deshabilita la suscripcion sin reintento | Confirmar | #96, #97, README push | `backend/src/push/application/subscription_delivery.py:send_to_subscription` |
| R-AVI-08 | Pedir la clave publica VAPID sin `VAPID_PUBLIC_KEY` configurada responde 503 | Confirmar | codigo vigente (#96) | `backend/routers/v2/push.py:get_vapid_public_key` |

### Preferencias del usuario en una empresa

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-09 | Cualquier miembro de la empresa lee y escribe solo sus propias preferencias: el destinatario sale del token y un cuerpo con `user_id` u otro campo extra responde 422 | Confirmar | #99 | `backend/routers/v2/push_preferences.py:save_push_preferences`, `backend/routers/v2/push_preferences_schemas.py:PushPreferencesIn` |
| R-AVI-10 | Sin preferencias guardadas, la lectura devuelve push apagado y avisos de turno y difusiones activos, sin crear la fila | Confirmar | #99 | `backend/src/push/application/use_cases/get_push_preferences.py:GetPushPreferencesUseCase` |
| R-AVI-11 | Al activar el push se fija `consent_at` y al desactivarlo `consent_revoked_at`; cada cambio conserva la otra fecha | Confirmar | #99 | `backend/src/push/application/use_cases/save_push_preferences.py:SavePushPreferencesUseCase` |
| R-AVI-12 | Guardar horas de silencio sin exactamente `start`, `end` y `timezone`, con hora no valida, inicio igual al fin o zona desconocida responde 422 | Confirmar | #99 | `backend/src/push/domain/notification_policy.py:validate_quiet_hours` |

### Ajustes de avisos de turno de la empresa

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-13 | Solo el manager de la empresa y el PA leen y escriben sus ajustes de avisos; un worker recibe 403 | Confirmar | #97 | `backend/routers/v2/notification_settings.py:save_notification_settings` |
| R-AVI-14 | En "ver como", leer o escribir los ajustes de avisos responde 403 (la lectura tambien) | Confirmar | #97 | `backend/routers/v2/notification_settings.py:_forbid_read_only_view` |
| R-AVI-15 | Sin ajustes guardados, la empresa esta en modo manual, sin correo de respaldo y con las plantillas por defecto | Confirmar | #97, README push | `backend/src/push/application/use_cases/get_notification_settings.py:GetNotificationSettingsUseCase` |
| R-AVI-16 | Una plantilla con variables distintas de `{empresa}`, `{tipo}`, `{fecha_inicio}` y `{fecha_fin}` responde 422 | Confirmar | #97, README push | `backend/src/push/domain/notification_policy.py:validate_templates` |
| R-AVI-17 | Una plantilla que menciona importes, tarifas, euros o el simbolo del euro responde 422 | Confirmar | #97, README push | `backend/src/push/domain/notification_policy.py:validate_templates` |

La auditoria del guardado esta en R-AUD-40.

### Avisos de turno y recordatorios

El requisito del modulo `push_notifications` para los avisos automaticos esta en R-MOD-17.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-18 | Crear, editar o anular turnos genera avisos al trabajador afectado solo si la empresa esta en modo automatico | Confirmar | #97, README push | `backend/src/push/application/use_cases/enqueue_work_log_notifications.py:EnqueueWorkLogNotificationsUseCase` |
| R-AVI-19 | No se genera aviso a quien realiza la propia accion sobre el turno | Confirmar | #97, README push | `backend/src/push/application/use_cases/enqueue_work_log_notifications.py:EnqueueWorkLogNotificationsUseCase` |
| R-AVI-20 | En una empresa suspendida solo se generan avisos de turno si actua el PA | Confirmar | #97, README push | `backend/src/push/application/use_cases/enqueue_work_log_notifications.py:EnqueueWorkLogNotificationsUseCase` |
| R-AVI-21 | El texto del aviso de turno sale solo de la plantilla y sus cuatro variables, sin importes, tarifas, nombres de personas ni descripcion del turno | Confirmar | #97, README push | `backend/src/push/application/use_cases/enqueue_work_log_notifications.py:WorkLogNoticeItem` |
| R-AVI-22 | Un fallo al generar o encolar los avisos no cambia la respuesta de la operacion sobre el turno | Confirmar | #97, README push | `backend/src/push/application/use_cases/enqueue_work_log_notifications.py:EnqueueWorkLogNotificationsUseCase` |
| R-AVI-23 | Un turno con hora de inicio que empieza en los proximos 60 minutos (Europe/Madrid) genera un recordatorio a su miembro activo | Confirmar | #99 | `backend/src/push/domain/notification_policy.py:REMINDER_MINUTES_BEFORE`, `backend/src/push/infrastructure/work_log_reminder_source.py:SqlAlchemyWorkLogReminderSource` |
| R-AVI-24 | El recordatorio solo se genera si la empresa esta activa, con el modulo push vigente y en modo automatico | Confirmar | #99 | `backend/src/push/application/use_cases/generate_work_log_reminders.py:GenerateWorkLogRemindersUseCase` |
| R-AVI-25 | El recordatorio solo se genera si el usuario tiene activados el push y los avisos de turno en esa empresa | Confirmar | #99 | `backend/src/push/application/use_cases/generate_work_log_reminders.py:GenerateWorkLogRemindersUseCase` |
| R-AVI-26 | Repetir la generacion no duplica el recordatorio del mismo usuario, empresa e inicio de turno | Confirmar | #99 | `backend/src/push/infrastructure/notification_event_repository.py:SqlAlchemyNotificationEventRepository.reminder_exists` |

### Difusiones

Los limites de titulo, cuerpo y destinatarios estan en [acceso-entrada.md](acceso-entrada.md). La auditoria esta en R-AUD-35 y el acceso del PA en R-ACC-101 y R-MOD-17.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-27 | Un worker o el manager de otra empresa que envia una difusion recibe 403 | Confirmar | #98, README push | `backend/routers/v2/notifications.py:broadcast_notification` |
| R-AVI-28 | En "ver como" una difusion responde 403, tambien para el PA | Confirmar | #98, README push | `backend/routers/v2/notifications.py:_forbid_read_only_view` |
| R-AVI-29 | Una difusion con un destinatario que no es miembro activo de la empresa responde 422 y no crea ningun aviso | Confirmar | #98, README push | `backend/src/push/application/use_cases/broadcast_notification.py:BroadcastNotificationUseCase` |
| R-AVI-30 | Una difusion sin destinatarios activos responde 422 sin consumir cuota | Confirmar | #98 | `backend/src/push/domain/notification_policy.py:MSG_BROADCAST_NO_RECIPIENTS` |
| R-AVI-31 | Una `url` de difusion que no sea una ruta relativa del propio sitio responde 422 | Confirmar | #98, README push | `backend/src/push/domain/notification_policy.py:validate_relative_url` |
| R-AVI-32 | La undecima difusion de una empresa dentro de la misma hora responde 429 | Confirmar | #98, README push | `backend/src/push/domain/notification_policy.py:BROADCAST_LIMIT_PER_HOUR` |
| R-AVI-33 | Si Redis no responde, el limite de difusiones no bloquea el envio | Confirmar | #98, README push | `backend/src/push/infrastructure/broadcast_adapters.py:RedisBroadcastRateLimiter` |
| R-AVI-34 | Una difusion aceptada responde 202 con el numero de avisos creados, uno por destinatario | Confirmar | #98, README push | `backend/routers/v2/notifications.py:broadcast_notification` |

### Despacho, estados y retencion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-35 | El envio se hace despues de la respuesta: la operacion que origina el aviso no espera al servicio push | Confirmar | #97, README push | `backend/src/push/infrastructure/background_tasks_queue.py:BackgroundTasksQueue` |
| R-AVI-36 | Un aviso de empresa solo se envia por push si el destinatario tiene en ella el push activo y activado su tipo (turnos o difusiones) | Confirmar | #99 | `backend/src/push/application/use_cases/dispatch_notification.py:DispatchNotificationUseCase`, `backend/src/push/domain/notification_policy.py:kind_preference_field` |
| R-AVI-37 | Dentro de las horas de silencio, el aviso de empresa se aplaza hasta que terminan | Confirmar | #99 | `backend/src/push/domain/notification_policy.py:quiet_window_end` |
| R-AVI-38 | Un aviso caducado, o que caducaria antes de terminar el silencio, queda `descartado` | Confirmar | #99 | `backend/src/push/application/use_cases/dispatch_notification.py:DispatchNotificationUseCase` |
| R-AVI-39 | Un fallo de envio distinto de 404/410 se intenta como mucho 3 veces por suscripcion; si ninguna recibe el aviso, queda `fallido` | Confirmar | #97, README push | `backend/src/push/domain/notification_policy.py:MAX_ATTEMPTS` |
| R-AVI-40 | Un aviso entregado a alguna suscripcion queda `enviado` con `sent_at` | Confirmar | #97, README push | `backend/src/push/application/use_cases/dispatch_notification.py:DispatchNotificationUseCase` |
| R-AVI-41 | Sin entrega por push (no permitido o sin suscripcion que responda), un alta o anulacion de turno sale por correo si la empresa tiene activo el respaldo | Confirmar | #97, README push | `backend/src/push/domain/notification_policy.py:EMAIL_FALLBACK_KINDS` |
| R-AVI-42 | Con push no permitido o sin suscripcion que responda (ninguna activa, o todas dadas de baja por 404/410) y sin respaldo de correo aplicable, el aviso queda `descartado` | Confirmar | #97, README push | `backend/src/push/application/use_cases/dispatch_notification.py:DispatchNotificationUseCase` |
| R-AVI-43 | Un aviso pendiente sin aplazamiento se reintenta desde el bucle periodico solo pasados 10 minutos de su creacion | Confirmar | #531, README push | `backend/src/push/domain/notification_policy.py:ORPHAN_GRACE_MINUTES` |
| R-AVI-44 | Un aviso pendiente sin aplazamiento con mas de 24 horas queda `descartado` sin push ni correo | Confirmar | #531, README push | `backend/src/push/domain/notification_policy.py:ORPHAN_MAX_AGE_HOURS` |
| R-AVI-45 | El error al despachar un aviso lo deja `fallido` y no detiene el resto del lote | Confirmar | #531, README push | `backend/src/push/application/use_cases/dispatch_notification.py:DispatchNotificationUseCase` |
| R-AVI-46 | Los avisos con mas de 90 dias se borran al despachar, como mucho 500 por despacho | Confirmar | #97, README push | `backend/src/push/domain/notification_policy.py:RETENTION_DAYS`, `backend/src/push/domain/notification_policy.py:CLEANUP_BATCH_SIZE` |

### Contadores de entrega

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-47 | Solo el PA fuera de "ver como" consulta los contadores de avisos de una empresa; manager y worker reciben 403 | Confirmar | #100, README push | `backend/routers/v2/admin/notification_stats.py:get_company_notification_stats_admin` |
| R-AVI-48 | Un periodo con `from` posterior a `to` o de mas de 90 dias responde 422 | Confirmar | #100, README push | `backend/src/push/application/use_cases/get_notification_stats.py:GetNotificationStatsUseCase` |
| R-AVI-49 | Los contadores son solo agregados, sin titulo, cuerpo, endpoint ni claves | Confirmar | #100, README push | `backend/src/push/domain/ports/notification_stats_port.py:NotificationStatsPort` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Endpoint que apunta a una IP | 422 | R-AVI-01 |
| Dispositivo compartido: otro usuario registra el mismo endpoint | La suscripcion pasa al nuevo usuario | R-AVI-03 |
| Horas de silencio que cruzan medianoche | Validas; incluyen el inicio y excluyen el fin | R-AVI-12, R-AVI-37 |
| Turno sin hora de inicio | No genera recordatorio | R-AVI-23 |
| Edicion de un grupo de turnos | Un aviso por cada turno del grupo | R-AVI-18 |
| Manager que crea su propio turno | Sin aviso | R-AVI-19 |
| Difusion rechazada por 422 o 429 | No crea avisos ni audita | R-AVI-29, R-AUD-35 |
| Destinatario sin preferencias, alta de turno y respaldo activo | Sale por correo | R-AVI-41 |
| Recordatorio o difusion con push no permitido o sin suscripcion que responda | `descartado`, sin correo | R-AVI-42 |
| Empresa inexistente en los contadores | 404 | R-AVI-47 |

## Relacion con otras entidades

- Turno (`turno.md`): su alta, edicion y borrado originan avisos (R-AVI-18).
- Modulo (`modulo.md`): R-MOD-17 exige `push_notifications`.
- Auditoria (`auditoria.md`): R-AUD-35 y R-AUD-40.
- Acceso (`acceso.md`): R-ACC-19, R-ACC-47, R-ACC-101 y R-ACC-105.
