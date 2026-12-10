# Contexto membership (membresia e invitaciones)

Responsabilidad: la membresia (`company_members`) y las invitaciones: alta,
baja, reactivacion, rol, estado, orden, ajustes y tarifas por miembro, limite
de miembros del plan, membresia activa y banderas de membresia del usuario, y
el ciclo de la invitacion (crear, reenviar, cancelar, previsualizar, aceptar).

Estructura: `application/use_cases/` (plano), `domain/entities/`
(`company_member.py`, `company_invitation.py`), `domain/ports/`
(`company_member_repository_port.py`, `company_invitation_repository_port.py`),
`infrastructure/` (repositorios y mappers SQLAlchemy).

## Reglas

- `R-MEM` (`docs/dominio/membresia.md`): R-MEM-04 a R-MEM-12, R-MEM-15,
  R-MEM-19, R-MEM-21 a R-MEM-25, entre otras.
- `R-ACC-04`, `R-ACC-18`, `R-ACC-22` (membresia activa y banderas).
- `R-AUD-17` a `R-AUD-20` (eventos de miembros).

## Puertos

- Expone: `CompanyMemberRepositoryPort`, `CompanyInvitationRepositoryPort`,
  `CalendarFeedTokenRepositoryPort` (tokens del feed iCal, issue #128).
- Casos de uso del token del feed iCal: `create_calendar_feed_token.py`,
  `revoke_calendar_feed_token.py`, `get_calendar_feed_token_status.py`.
- Repositorio del token: `infrastructure/calendar_feed_token_repository.py`.
- Consume de otros contextos: `CompanyRepositoryPort` y `Company` (company),
  `UserRepositoryPort` (access), `AuditLogPort` (audit), excepciones y
  `commit_or_rollback` (shared).
- Dependencias directas con company (se documentan, no se corrigen aqui):
  importa `MemberDetail`, `member_snapshot`, `MSG_COMPANY_NOT_FOUND` y
  `MSG_MEMBER_NOT_FOUND` de `company/application/use_cases/common.py`, y
  `DEPENDENT_DATA_MESSAGE` de `company/infrastructure/company_repository.py`.
  `plan_limits` vive aqui. A su vez, company y access importan entidades y
  puerto de miembros de este contexto.

## Endpoints

- `/api/v2/companies/{company_id}/members*` y `/rates`
  (`backend/routers/v2/members.py`).
- `/api/v2/companies/{company_id}/invitations*`, `/api/v2/invitations/preview`
  y `/api/v2/invitations/accept` (`backend/routers/v2/invitations.py`).
- `/api/v2/admin/companies/{company_id}/members*` e `/invitations*`
  (`backend/routers/v2/admin/members.py`, `admin/invitations.py`).
- v1: `backend/routers/deps.py` usa la membresia activa.

## Tests

```bash
cd backend && pytest tests/membership/
```
