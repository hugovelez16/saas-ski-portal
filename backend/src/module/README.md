# Contexto module (modulos y suscripciones)

Responsabilidad: catalogo de modulos (`app_modules`) y suscripciones de
empresa (`module_subscriptions`): alta, edicion, listado y consulta de modulos,
y alta, edicion y listado de suscripciones. Tambien los meses activos o
inactivos del plan de cada empresa (`company_plan_months`, #279): lectura y
marcado solo por el PA, con auditoria `company.plan_months_changed`.

Estructura: `application/use_cases/` (plano), `domain/entities/`
(`app_module.py`, `module_subscription.py`, `company_plan_month.py`),
`domain/ports/module_repository_port.py` (`ModuleRepositoryPort` y
`ModuleSubscriptionRepositoryPort`), `domain/ports/company_plan_month_repository_port.py`,
`infrastructure/` (repositorios SQLAlchemy).

## Reglas

- `R-MOD` (`docs/dominio/modulo.md`): entre otras R-MOD-01, R-MOD-05,
  R-MOD-11, R-MOD-12, R-MOD-16, R-MOD-22 (meses del plan, #279).
- `R-AUD-31` (`docs/dominio/auditoria.md`): `company.plan_months_changed`.
- `R-EMP-26`.

## Puertos

- Expone: `ModuleRepositoryPort`, `ModuleSubscriptionRepositoryPort`,
  `CompanyPlanMonthRepositoryPort`.
- Consume de otros contextos: `CompanyRepositoryPort` (company), `AuditLogPort`
  (audit), excepciones y `commit_or_rollback` (shared).

## Endpoints

- `/api/v2/modules`, `/api/v2/modules/me`, `/api/v2/modules/subscriptions`
  (`backend/routers/v2/modules.py`).
- `/api/v2/admin/modules*` y `/api/v2/admin/modules/subscriptions*`
  (`backend/routers/v2/admin/modules.py`).
- `/api/v2/admin/companies/{company_id}/plan-months` (GET) y
  `/api/v2/admin/companies/{company_id}/plan-months/{month}` (PUT), solo PA
  (`backend/routers/v2/admin/plan_months.py`).
- v1: `backend/routers/deps.py` usa el repositorio de modulos.

## Tests

```bash
cd backend && pytest tests/module/
```
