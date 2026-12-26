# Contexto company (empresa)

Responsabilidad: la empresa (`companies`): alta, consulta, listado, edicion de
datos, ajustes, tipos de turno e impuestos, borrado con dependencias y uso de
las definiciones de turno. Los miembros e invitaciones son de `membership`.

Estructura: `application/use_cases/` (plano), `domain/entities/company.py`,
`domain/ports/company_repository_port.py`, `infrastructure/`
(`company_repository.py`, `company_mapper.py`).

## Reglas

- `R-EMP` (`docs/dominio/empresa.md`): entre otras R-EMP-06, R-EMP-07, R-EMP-52, R-EMP-16, R-EMP-17,
  R-EMP-21, R-EMP-23, R-EMP-40, R-EMP-41.
- `R-AUD-10` a `R-AUD-16` (eventos de empresa, `common.py:COMPANY_EVENT_ACTIONS`).

## Puertos

- Expone: `CompanyRepositoryPort`.
- Consume de otros contextos: `CompanyMemberRepositoryPort` y `CompanyMember`
  (membership), `UserRepositoryPort` y `User` (access), `AuditLogPort` (audit),
  excepciones y `commit_or_rollback` (shared).
- La consumen: membership importa de `application/use_cases/common.py`
  (`MemberDetail`, `member_snapshot`, mensajes) y `DEPENDENT_DATA_MESSAGE` de
  `infrastructure/company_repository.py`; access importa
  las piezas de alta de empresa autonoma de `autonomous_company.py`. Se documentan, no se corrigen.

## Endpoints

- `/api/v2/companies`, `/api/v2/companies/{company_id}` (y `/settings`,
  `/worklog-definitions`, `/worklog-definitions/usage`, `/name`), `/api/v2/me/companies` (GET y POST), `/api/v2/users/{user_id}/companies`
  (`backend/routers/v2/companies.py`).
- `/api/v2/admin/companies*` (`backend/routers/v2/admin/companies.py`).

## Tests

```bash
cd backend && pytest tests/company/
```
