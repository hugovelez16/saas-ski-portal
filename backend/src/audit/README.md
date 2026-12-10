# Contexto audit (auditoria)

Responsabilidad: registrar eventos en `audit_logs` (puerto `AuditLogPort`) y,
solo para administradores de plataforma, consultarlos y purgarlos
(`AuditQueryPort`). El evento se anade a la transaccion en curso; `record()` no
confirma y `commit()` solo se usa cuando la auditoria es la unica escritura del
caso de uso.

Estructura:

- `domain/entities/audit_log_entry.py`: `AuditLogEntry`, evento con `actor_email`.
- `domain/constants.py`: `AUDIT_PURGED_ACTION` (igual a `audit.AuditAction.AUDIT_PURGED`).
- `domain/cutoff.py`: normalizacion a UTC naive y validacion de la fecha limite de purga.
- `domain/ports/audit_port.py`: `AuditLogPort` (escritura). `record()` devuelve el
  id del evento creado.
- `domain/ports/audit_query_port.py`: `AuditQueryPort` (consulta, conteo y borrado
  de purga, catalogo de acciones).
- `application/use_cases/`: `ListAuditLogsUseCase`, `ListAuditActionsUseCase`,
  `PreviewAuditPurgeUseCase`, `PurgeAuditLogsUseCase`.
- `infrastructure/audit_repository.py`: `SqlAlchemyAuditLog` (delega en
  `backend/audit.py:record_audit`).
- `infrastructure/audit_query_repository.py`: `SqlAlchemyAuditQuery`.

## Reglas

- `R-AUD` (`docs/dominio/auditoria.md`): R-AUD-01 (misma transaccion que el
  cambio auditado), R-AUD-07 (el filtro por empresa aisla y nunca devuelve
  eventos sin empresa), R-AUD-28 (purga manual: borra `created_at < before`
  salvo los apuntes `audit.purged`, la fecha no puede ser futura y deja un
  apunte `audit.purged` en la misma transaccion). Cada evento concreto lo emite
  el contexto que lo produce.
- Fechas: `created_at` es naive en UTC; las fechas con zona horaria se convierten
  antes de filtrar. Errores de validacion: `ValidationDomainException` (422).

## Puertos

- Expone: `AuditLogPort` (lo consumen access, company y membership) y
  `AuditQueryPort` (lo consume la consulta y purga de plataforma).
- Consume: `commit_or_rollback` (shared).

## Endpoints

Todos exigen administrador de plataforma (`deps.require_platform_admin`), en
`backend/routers/v2/admin/audit_logs.py` (esquemas en
`backend/routers/v2/audit_schemas.py`, inyeccion en `backend/routers/v2/deps.py`):

- `GET /api/v2/admin/audit-logs`: listado paginado con filtros (`company_id`,
  `actor_user_id`, `target_user_id`, `action`, `from`, `to`, `limit`, `offset`).
- `GET /api/v2/admin/audit-logs/actions`: catalogo de acciones.
- `GET /api/v2/admin/audit-logs/purge-preview?before=`: eventos que borraria la purga.
- `POST /api/v2/admin/audit-logs/purge`: purga y apunte `audit.purged`.

Los endpoints v1 `/audit-logs` se retiraron (#234).

## Tests

```bash
cd backend && pytest tests/audit/ tests/routers/test_audit_logs.py
```
