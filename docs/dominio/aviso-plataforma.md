# Aviso: plataforma y alertas operativas

Prefijo: `R-AVI` (numeracion compartida con [aviso.md](aviso.md)). Tablas: `admin_notification_preferences`, `notification_events`. Modelos: `AdminNotificationPreferences`, `NotificationEvent` (`backend/models.py`).
Entidad de dominio: `backend/src/push/domain/entities/admin_notification_preferences.py`.

Avisos al administrador de plataforma (PA): reportes de soporte, registros y alertas operativas. La matriz de eventos esta en [../producto/notificaciones-administrador.md](../producto/notificaciones-administrador.md). El acceso a las preferencias del PA y la separacion respecto de las de empresa estan en R-ACC-105.

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `user_id` | UUID | Si | PA propietario; una fila por usuario |
| `push_enabled` | booleano | Si | Por defecto falso |
| `push_support_reports`, `push_registrations`, `push_operational_alerts` | booleano | Si | Categorias de push; por defecto verdaderas |
| `email_support_reports`, `email_operational_alerts` | booleano | Si | Correo; por defecto verdaderos |
| `quiet_hours` | JSONB | No | `{start, end, timezone}` (R-AVI-12) |
| `consent_at`, `consent_revoked_at` | fecha y hora | No | Ultimo consentimiento y ultima baja |

## Reglas

### Destinatarios, contenido y despacho

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-50 | Un aviso de plataforma se crea para cada usuario con rol PA que este activo en el momento de encolarlo | Confirmar | documento de producto (pregunta 4 de #402) | `backend/src/push/infrastructure/platform_admin_recipients.py:SqlAlchemyPlatformAdminRecipients` |
| R-AVI-51 | El push de un aviso de plataforma va a todas las suscripciones activas del PA | Confirmar | documento de producto (pregunta 5 de #402) | `backend/src/push/application/use_cases/dispatch_admin_notification.py:AdminNotificationDispatcher` |
| R-AVI-52 | El texto y la ruta de cada aviso de plataforma son fijos por tipo y solo admiten un numero, sin datos personales ni texto libre | Confirmar | #467, documento de producto 2.1 | `backend/src/push/domain/admin_notification_policy.py:ADMIN_PAYLOADS`, `backend/src/push/domain/admin_notification_policy.py:build_admin_payload` |
| R-AVI-53 | Un fallo al encolar un aviso de plataforma no cambia el resultado de la operacion que lo origina | Confirmar | #467, README push | `backend/src/push/application/use_cases/enqueue_platform_admin_notification.py:EnqueuePlatformAdminNotificationUseCase` |
| R-AVI-54 | El PA recibe push de un aviso solo con el push activado y la categoria de ese aviso activa | Confirmar | #467, README push | `backend/src/push/domain/admin_notification_policy.py:admin_push_allowed` |
| R-AVI-55 | Al activar o desactivar su push, el PA fija `consent_at` o `consent_revoked_at` y conserva la otra fecha | Confirmar | #467 | `backend/src/push/application/use_cases/save_admin_notification_preferences.py:SaveAdminNotificationPreferencesUseCase` |
| R-AVI-56 | Las horas de silencio del PA aplazan el push de los avisos P2 y P3 | Confirmar | #467, documento de producto 2 | `backend/src/push/application/use_cases/dispatch_admin_notification.py:AdminNotificationDispatcher` |
| R-AVI-57 | Los avisos P1 (correo de verificacion, Redis, cola y bucle) ignoran las horas de silencio | Confirmar | #467, documento de producto 2 y 6 | `backend/src/push/domain/admin_notification_policy.py:ignores_quiet_hours`, `backend/src/push/domain/admin_notification_policy.py:KIND_PRIORITY` |
| R-AVI-58 | Con el correo operativo activo, un aviso operativo P1 se envia tambien por correo, haya llegado o no el push | Confirmar | #467, documento de producto 6 | `backend/src/push/domain/admin_notification_policy.py:admin_email_wanted` |
| R-AVI-59 | Con el correo operativo activo, un aviso operativo P2 se envia por correo solo si el push no llego | Confirmar | #467, documento de producto 6 | `backend/src/push/domain/admin_notification_policy.py:admin_email_wanted` |
| R-AVI-60 | El despacho de avisos de soporte y de registros no envia correo | Confirmar | #467, README push | `backend/src/push/domain/admin_notification_policy.py:admin_email_wanted` |

### Registros y abuso

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-61 | Hasta 10 altas publicas en 60 minutos, cada alta genera un aviso individual al PA | Confirmar | #469, documento de producto 2 | `backend/src/push/domain/registration_burst_policy.py:decide_registration_notice` |
| R-AVI-62 | Por encima de 10 altas en 60 minutos se envia como mucho un resumen por ventana | Confirmar | #469, documento de producto 2 | `backend/src/push/application/use_cases/notify_public_registration.py:NotifyPublicRegistrationUseCase` |
| R-AVI-63 | Cinco rechazos por dominio desechable en 15 minutos generan un aviso agrupado al PA | Cerrado | #402 (pregunta 1), #470 | `backend/src/push/domain/registration_abuse_policy.py:ABUSE_THRESHOLDS` |
| R-AVI-64 | Tres respuestas 429 por limite de registro o reenvio en 15 minutos generan un aviso agrupado al PA | Cerrado | #402 (pregunta 1), #470 | `backend/src/push/domain/registration_abuse_policy.py:ABUSE_THRESHOLDS` |
| R-AVI-65 | Las verificaciones de correo fallidas solo avisan al PA al llegar a 15 en 15 minutos | Cerrado | #402 (pregunta 1), #470 | `backend/src/push/domain/registration_abuse_policy.py:ABUSE_THRESHOLDS` |
| R-AVI-66 | Tras un aviso de abuso no se repite el de ese tipo durante 60 minutos | Confirmar | #470, documento de producto 2 | `backend/src/push/domain/registration_abuse_policy.py:ABUSE_COOLDOWN_SECONDS` |
| R-AVI-67 | Si Redis no responde, no se envian avisos de abuso y la peticion no falla por ello | Confirmar | #470, documento de producto 6 | `backend/src/push/infrastructure/abuse_counter.py:RedisAbuseCounter` |

### Alertas operativas

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AVI-68 | El fallo al enviar un correo de verificacion o reenvio genera de inmediato un aviso al PA | Confirmar | documento de producto (pregunta 3 de #402), #471 | `backend/src/push/infrastructure/operational_alert_triggers.py:alert_verification_email_failed` |
| R-AVI-69 | Redis caido, detectado por un limitador o por 2 comprobaciones seguidas del bucle, genera un aviso al PA | Confirmar | documento de producto (pregunta 3 de #402), #471 | `backend/src/push/infrastructure/operational_alert_triggers.py:schedule_redis_down_alert`, `backend/src/push/domain/admin_notification_policy.py:REDIS_FAILURES_THRESHOLD` |
| R-AVI-70 | Una empresa con 10 avisos fallidos en 60 minutos, o 5 que sean al menos el 30 % de enviados mas fallidos, genera un aviso al PA | Confirmar | #471, documento de producto 2 | `backend/src/push/domain/admin_notification_policy.py:company_push_failures_exceeded` |
| R-AVI-71 | 20 avisos pendientes con 10 minutos o mas de retraso, o 5 con mas de 15, generan un aviso de cola acumulada al PA | Confirmar | #471, documento de producto 2 | `backend/src/push/domain/admin_notification_policy.py:queue_backlog_exceeded` |
| R-AVI-72 | Tres ciclos consecutivos fallidos del bucle de avisos generan un aviso al PA | Confirmar | #471, documento de producto 2 | `backend/src/push/domain/admin_notification_policy.py:LOOP_FAILURES_THRESHOLD` |
| R-AVI-73 | Las alertas de correo de verificacion, Redis, bucle y cola no se repiten antes de 30 minutos por tipo, comprobado en base de datos | Confirmar | #471, documento de producto 2 y 6 | `backend/src/push/infrastructure/operational_alerts.py:platform_alert_in_cooldown` |
| R-AVI-74 | La alerta de fallos push no se repite para la misma empresa antes de 60 minutos | Confirmar | #471, documento de producto 2 | `backend/src/push/domain/admin_notification_policy.py:COMPANY_FAILURE_ALERT_COOLDOWN_MINUTES` |
| R-AVI-75 | El fallo de una regla de alerta operativa no impide evaluar las demas | Confirmar | #471 | `backend/src/push/infrastructure/operational_alerts.py:evaluate_operational_alerts` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| No hay ningun PA activo | No se crea ningun aviso | R-AVI-50 |
| PA sin preferencias guardadas y alerta P1 | Sin push; sale por correo | R-AVI-54, R-AVI-58 |
| PA sin preferencias guardadas y aviso de soporte | El aviso queda `descartado` | R-AVI-54, R-AVI-60 |
| Alerta P2 dentro de las horas de silencio, PA con el push permitido | Se aplaza sin push ni correo | R-AVI-56, R-AVI-59 |
| Alerta P2, PA sin el push permitido y con correo operativo activo | El correo sale de inmediato | R-AVI-59 |
| Verificaciones fallidas sueltas | Sin aviso | R-AVI-65 |
| Reinicio del proceso | El cooldown en base de datos se mantiene; el de fallos por empresa, en memoria, se pierde | R-AVI-73, R-AVI-74 |
| Aviso de plataforma y contadores por empresa | No cuenta en ninguna empresa | R-ACC-105 |

## Relacion con otras entidades

- Aviso (`aviso.md`): comparten suscripciones, estados, reintentos y retencion (R-AVI-07, R-AVI-39, R-AVI-46).
- Acceso (`acceso.md`): R-ACC-84, R-ACC-85, R-ACC-90, R-ACC-92 y R-ACC-105.
