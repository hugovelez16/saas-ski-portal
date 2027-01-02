# Soporte

Prefijo: `R-SOP`. Tabla: `support_reports`. Modelo: `SupportReport` (`backend/models.py`).
Entidad de dominio: `backend/src/support/domain/entities/support_report.py`.

Un reporte de soporte es el aviso que un usuario envia desde la aplicacion al
equipo de soporte: manual (escrito por el usuario) o de error (con detalle
tecnico). El PA los consulta y marca como resueltos. El soporte del PA mediante
suplantacion (ADR-0012) se regula en `acceso.md`, no aqui.

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `id` | UUID | Si | Identificador |
| `user_id` | UUID | Si | Autor; sale de la sesion (R-SOP-03) |
| `company_id` | UUID | No | Empresa activa de la sesion; vacio si no hay (R-SOP-03) |
| `type` | texto | Si | `manual` o `error` |
| `subject` | texto | Solo en `manual` | Maximo 200 caracteres |
| `description` | texto | Solo en `manual` | Maximo 5000 caracteres |
| `url` | texto | No | Maximo 2000 caracteres |
| `technical_detail` | JSONB | No | Solo en `error`: `endpoint` (500), `method` (10), `status`, `message` (1000) y `request_id` (64); maximo 4096 bytes |
| `user_agent` | texto | No | Cabecera `User-Agent`, recortada a 500 caracteres |
| `status` | texto | Si | `nuevo` (al crear) o `resuelto` |
| `created_at` | fecha y hora | Si | Instante de creacion, en UTC |

## Reglas

### Envio

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-SOP-01 | Cualquier usuario con sesion completa crea un reporte y recibe 201 con su `id` | Confirmar | #59 | `backend/routers/v2/support.py:create_support_report` |
| R-SOP-02 | Crear un reporte sin sesion responde 401 | Confirmar | #59 | `backend/routers/v2/support.py:create_support_report` |
| R-SOP-03 | El autor y la empresa del reporte salen de la sesion; un `user_id` o `company_id` en el cuerpo se ignora | Confirmar | #59 | `backend/routers/v2/support.py:create_support_report`, `backend/routers/v2/support_schemas.py:SupportReportIn` |
| R-SOP-04 | Un reporte `manual` sin `subject` o sin `description`, o con solo espacios, responde 422 | Confirmar | #59 | `backend/routers/v2/support_schemas.py:SupportReportIn`, `backend/src/support/application/use_cases/create_support_report.py:CreateSupportReportUseCase` |
| R-SOP-05 | Un reporte `manual` con `technical_detail` responde 422 | Confirmar | #59 | `backend/routers/v2/support_schemas.py:SupportReportIn` |
| R-SOP-06 | Un `technical_detail` de mas de 4096 bytes serializado responde 422 | Confirmar | #59 | `backend/routers/v2/support_schemas.py:MAX_TECHNICAL_DETAIL_BYTES` |
| R-SOP-07 | Un `technical_detail` con una clave fuera de las de la tabla Campos responde 422 | Confirmar | #59 | `backend/routers/v2/support_schemas.py:TechnicalDetailIn` |
| R-SOP-08 | Cada usuario crea como maximo 5 reportes por hora; el siguiente responde 429 | Confirmar | #59 | `backend/src/support/infrastructure/support_rate_limiter.py:RedisSupportRateLimiter` |
| R-SOP-09 | Un reporte rechazado por validacion no consume cuota del limite R-SOP-08 | Confirmar | #59 | `backend/src/support/application/use_cases/create_support_report.py:CreateSupportReportUseCase` |
| R-SOP-10 | Si Redis no responde al contar, el reporte se admite | Confirmar | #59 | `backend/src/support/infrastructure/support_rate_limiter.py:RedisSupportRateLimiter` |

### Notificacion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-SOP-11 | El correo del reporte va a los PA activos sin fila de preferencias o con `email_support_reports` activado | Confirmar | #469 | `backend/src/support/infrastructure/platform_support_notifier.py:PlatformSupportNotifier` |
| R-SOP-12 | El correo del reporte va tambien a `SUPPORT_EMAIL` si esta definida, sin destinatarios duplicados | Confirmar | #469 | `backend/src/support/infrastructure/platform_support_notifier.py:PlatformSupportNotifier` |
| R-SOP-13 | Cada reporte guardado encola el aviso push `pa_support_report_created`, sin datos del reporte | Confirmar | #469 | `backend/src/support/infrastructure/platform_support_notifier.py:PlatformSupportNotifier` |
| R-SOP-14 | Un fallo al notificar (cola o SMTP) no impide guardar el reporte ni responder 201 | Confirmar | #59, #469 | `backend/src/support/application/use_cases/create_support_report.py:CreateSupportReportUseCase`, `backend/src/support/infrastructure/platform_support_notifier.py:PlatformSupportNotifier` |
| R-SOP-15 | El correo escapa en HTML el texto del usuario y el `technical_detail`, y reduce el asunto a una linea | Confirmar | #59 | `backend/src/support/infrastructure/platform_support_notifier.py:_send_support_email` (delega en `backend/email_utils.py:send_support_report_email`) |

### Administracion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-SOP-16 | Solo el PA lista, consulta y cambia de estado los reportes; manager y worker reciben 403 | Confirmar | #359 (guarda comun: R-ACC-25) | `backend/routers/v2/admin/support_reports.py:router` |
| R-SOP-17 | El listado ordena los reportes por fecha descendente | Confirmar | #359 | `backend/src/support/infrastructure/support_report_repository.py:SqlAlchemySupportReportRepository` |
| R-SOP-18 | El listado admite filtrar por `status` y por `type`; un valor desconocido responde 422 | Confirmar | #359 | `backend/routers/v2/admin/support_reports.py:list_support_reports_admin`, `backend/src/support/application/use_cases/list_support_reports.py:ListSupportReportsUseCase` |
| R-SOP-19 | El listado se pagina con `limit` de 1 a 200 (por defecto 50) y `offset` no negativo; fuera de rango responde 422 | Confirmar | #359 | `backend/routers/v2/admin/support_reports.py:list_support_reports_admin` |
| R-SOP-20 | Consultar o cambiar un reporte que no existe responde 404 | Confirmar | #359 | `backend/src/support/application/use_cases/get_support_report.py:GetSupportReportUseCase`, `backend/src/support/application/use_cases/update_support_report_status.py:UpdateSupportReportStatusUseCase` |
| R-SOP-21 | El PA cambia el estado de un reporte entre `nuevo` y `resuelto`, en ambos sentidos | Confirmar | #359 | `backend/src/support/application/use_cases/update_support_report_status.py:UpdateSupportReportStatusUseCase` |
| R-SOP-22 | La consulta del PA devuelve el correo del autor y el nombre de la empresa | Confirmar | #359 | `backend/src/support/infrastructure/support_report_repository.py:SqlAlchemySupportReportRepository` |

La auditoria del cambio de estado es R-AUD-41.

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Sexto reporte del mismo usuario en una hora | 429 | R-SOP-08 |
| Reporte `manual` con `subject` de solo espacios | 422 sin consumir cuota | R-SOP-04, R-SOP-09 |
| Reporte `error` sin `subject` ni `description` | 201 | R-SOP-04 |
| Redis caido | El reporte se admite sin limite | R-SOP-10 |
| Sin PA destinatarios ni `SUPPORT_EMAIL` | 201; no se envia correo, se registra un aviso y el push se encola | R-SOP-12, R-SOP-13 |
| PA repite el estado actual | 200 sin cambios ni evento de auditoria | R-AUD-41 |
| Envio de un reporte durante una suplantacion | 403 | R-ACC-66 |

## Relacion con otras entidades

- Acceso (`acceso.md`): R-ACC-25 (guarda de `/api/v2/admin`) y R-ACC-66 a
  R-ACC-68 (suplantacion de solo lectura, el mecanismo de soporte de ADR-0012).
- Auditoria (`auditoria.md`): R-AUD-41.
- Empresa (`empresa.md`): el reporte guarda la empresa activa de la sesion.
