# Nucleo shared

Solo lo que ningun contexto posee y todos usan:

- `domain/domain_exceptions.py`: `DomainException` y su jerarquia. Los casos de
  uso las lanzan y los routers las traducen a HTTP.
- `infrastructure/persistence/transaction.py`: `commit_or_rollback`, usado por
  los repositorios SQLAlchemy.

No se anade aqui nada que tenga dueno: JWT, TOTP, reset y hasher son de
`access`; `AuditLogPort` es de `audit`.

## Tests

```bash
cd backend && pytest tests/shared/
```
