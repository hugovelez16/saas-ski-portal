# Contexto module (modulos y suscripciones)

Responsabilidad: catalogo de modulos (`app_modules`) y suscripciones de
empresa (`module_subscriptions`): alta, edicion, listado y consulta de modulos,
y alta, edicion y listado de suscripciones.

Estructura: `application/use_cases/` (plano), `domain/entities/`
(`app_module.py`, `module_subscription.py`),
`domain/ports/module_repository_port.py` (`ModuleRepositoryPort` y
`ModuleSubscriptionRepositoryPort`), `infrastructure/` (repositorios
SQLAlchemy).

## Reglas

- `R-MOD` (`docs/dominio/modulo.md`): entre otras R-MOD-01, R-MOD-05,
  R-MOD-11, R-MOD-12, R-MOD-16.
- `R-EMP-26`.

## Puertos

- Expone: `ModuleRepositoryPort`, `ModuleSubscriptionRepositoryPort`.
- Consume de otros contextos: `CompanyRepositoryPort` (company), excepciones y
  `commit_or_rollback` (shared).

## Endpoints

- `/api/v2/modules`, `/api/v2/modules/me`, `/api/v2/modules/subscriptions`
  (`backend/routers/v2/modules.py`).
- `/api/v2/admin/modules*` y `/api/v2/admin/modules/subscriptions*`
  (`backend/routers/v2/admin/modules.py`).
- v1: `backend/routers/deps.py` usa el repositorio de modulos.

## Tests

```bash
cd backend && pytest tests/module/
```
