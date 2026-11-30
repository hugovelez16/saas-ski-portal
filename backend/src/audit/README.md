# Contexto audit (auditoria)

Responsabilidad: el puerto con el que los casos de uso registran eventos en
`audit_logs` y su implementacion SQLAlchemy. El evento se anade a la
transaccion en curso; `record()` no confirma y `commit()` solo se usa cuando la
auditoria es la unica escritura del caso de uso.

Estructura: `domain/ports/audit_port.py` (`AuditLogPort`) e
`infrastructure/audit_repository.py` (`SqlAlchemyAuditLog`, que delega en
`backend/audit.py:record_audit`).

## Reglas

- `R-AUD` (`docs/dominio/auditoria.md`): R-AUD-01 (misma transaccion que el
  cambio auditado). Cada evento concreto lo emite el contexto que lo produce.
- La consulta y la purga de `audit_logs` siguen fuera de `src/`
  (`backend/routers/v2/admin/audit_logs.py`, `backend/crud.py`).

## Puertos

- Expone: `AuditLogPort` (lo consumen access, company y membership).
- Consume: `commit_or_rollback` (shared).

## Endpoints

- Ninguno propio. La inyeccion esta en `backend/routers/v2/auth_deps.py` y
  `backend/routers/v2/deps.py`.

## Tests

```bash
cd backend && pytest tests/audit/
```
