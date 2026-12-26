# Contexto support (reportes de soporte)

Responsabilidad: registrar en `support_reports` los reportes que el usuario envia desde la
aplicacion (manuales, o de error con detalle tecnico), aplicar el limite por usuario y
notificarlos por correo al equipo de soporte (issue #59).

Estructura:

- `domain/entities/support_report.py`: `SupportReport`, `SupportReportView` (dataclass, ids en texto).
- `domain/ports/support_report_repository_port.py`: `SupportReportRepositoryPort` (`add`, `list_reports`, `get_by_id`, `update_status`).
- `domain/ports/support_notifier_port.py`: `SupportNotifierPort` (`notify`).
- `domain/ports/support_rate_limiter_port.py`: `SupportRateLimiterPort` (`allow`).
- `application/use_cases/create_support_report.py`: `CreateSupportReportUseCase`.
- `application/use_cases/list_support_reports.py`: `ListSupportReportsUseCase` (issue #359).
- `application/use_cases/get_support_report.py`: `GetSupportReportUseCase` (issue #359).
- `application/use_cases/update_support_report_status.py`: `UpdateSupportReportStatusUseCase` (issue #359).
- `infrastructure/support_report_repository.py`: `SqlAlchemySupportReportRepository`.
- `infrastructure/platform_support_notifier.py`: `PlatformSupportNotifier` (issue #469). Encola el aviso push
  `pa_support_report_created` y programa en background el correo (`email_utils.send_support_report_email` con
  destinatarios explicitos).
- `infrastructure/support_rate_limiter.py`: `RedisSupportRateLimiter` (5 por hora, sobre
  `redis_manager.incr_with_expire`).

## Reglas

- Validacion (`ValidationDomainException`, 422): un reporte `manual` exige `subject` y
  `description` no vacios tras quitar espacios. `technical_detail` solo admite `error`.
- Orden: validacion antes que el limite, para que una peticion invalida no consuma cuota.
- Limite (`RateLimitExceededException`, 429): 5 reportes por usuario y ventana de 1 hora,
  clave `support_report:rate:<user_id>`. Si Redis no responde, se permite (fail-open).
- El reporte se guarda con `status = 'nuevo'` y `created_at` en UTC. El fallo del correo
  se registra en log y no impide guardar ni devolver el id.
- `user_id` y `company_id` salen siempre del token, nunca del cuerpo de la peticion.
- El correo escapa en HTML todo el texto del usuario y del `technical_detail`; el asunto
  se reduce a una linea para evitar inyeccion de cabeceras.
- Destinatarios del correo (#469): los PA activos sin fila de preferencias o con
  `email_support_reports` no desactivado, mas `SUPPORT_EMAIL` si esta definida (sin duplicados).
  Sin ninguno: se registra un warning y no se programa correo. El push se encola siempre.
- El correo se programa como tarea de background; un fallo de cola o de SMTP se registra y no
  afecta a la respuesta.

## Puertos

- Expone: nada a otros contextos. El endpoint `POST /v2/support/reports` lo usa
  `backend/routers/v2/support.py`, con las dependencias de `backend/routers/v2/deps.py`
  (`get_create_support_report_use_case`, `get_support_notifier`, `get_support_rate_limiter`).
- Consume: `commit_or_rollback` (shared), `redis_manager` (raiz de `backend/`) y el envio
  de correo de `backend/email_utils.py`.

## Persistencia

- Tabla `support_reports` (migracion `b7e1a0d10018`): CHECK de `type` ('manual', 'error') y
  de `status` ('nuevo', 'resuelto'); indice `(user_id, created_at)`.

## Tests

```bash
cd backend && pytest tests/support/ tests/routers/v2/test_v2_support.py tests/test_support_email.py
```
