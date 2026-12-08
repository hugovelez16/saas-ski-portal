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
- `/api/v2/companies/{company_id}/usage` (GET), panel de consumo del mes en curso
  para el manager de la empresa o el PA (`backend/routers/v2/usage.py`).
- `/api/v2/admin/usage-report?month=YYYY-MM` (GET), informe de uso de todas las
  escuelas, solo PA (`backend/routers/v2/admin/usage_report.py`).

## Casos de uso de consumo (#281)

- `GetCompanyUsagePanelUseCase` (`application/use_cases/get_company_usage_panel.py`):
  panel de una empresa en un mes (plan, picos, adicionales e importe previsto).
- `GetUsageReportUseCase` (`application/use_cases/get_usage_report.py`): una fila
  por empresa en un mes, ordenada por nombre.
- `usage_common.py`: calculo compartido del pico mensual (max de fila y activos
  en el mes en curso; null en meses pasados sin fila) y del panel por plan.
- Puertos: `list_by_month` en `CompanyMonthlyUsageRepositoryPort` y
  `CompanyPlanMonthRepositoryPort` (una consulta por mes; el conteo de activos del mes en curso es una consulta por empresa).
- v1: `backend/routers/deps.py` usa el repositorio de modulos.

## Tests

```bash
cd backend && pytest tests/module/
```
