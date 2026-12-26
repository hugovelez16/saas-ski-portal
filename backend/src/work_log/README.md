# Contexto work_log (turnos, tarifa y calculo)

Responsabilidad: el turno (`work_logs`) y su importe: alta, alta masiva,
edicion (con grupo), vista previa de recalculo y borrado, con calculo de bruto
y neto, tarifa por tipo, extras e impuestos, y la foto del calculo
(`calculation_snapshot`).

Estructura:
- `application/use_cases/`: `create_work_log.py`, `create_work_log_bulk.py`,
  `update_work_log.py`, `preview_work_log_recalculation.py`,
  `recalculate_missing_extras.py` (#564), `delete_work_log.py`; auxiliares en `compute_updated_values.py` y
  `write_common.py` (#231). Lecturas (#232): `list_work_logs.py`,
  `get_work_log_summary.py`, `get_work_log_report.py`,
  `get_billing_summary.py`, `get_daily_report.py`.
- `domain/`: `entities/work_log.py`, `errors.py`, `ports/`
  (`work_log_repository_port.py`, `dashboard_cache_port.py`), `services/`
  (`work_log_calculation_service.py`, motor unico de importes
  `calculate_work_log`, #230; `overlap.py`), `value_objects/` (`money`,
  `work_duration`, `rate_definition`, `tax_configuration`,
  `calculation_snapshot`, `worklog_dates`).
- `infrastructure/`: repositorio y mapper SQLAlchemy, `dashboard_cache.py`
  (invalidacion de `dashboard_summary:{company_id}:*` en Redis; un fallo se
  registra y no rompe la escritura).
- Feed iCal (#128): `domain/services/icalendar_serializer.py` (VCALENDAR puro:
  `serialize_calendar`, `escape_text`, `fold_line`), `domain/ports/calendar_feed_access_port.py`
  (`CalendarFeedAccessPort`, `CalendarFeedScope`), `application/use_cases/get_calendar_feed.py`
  (`GetCalendarFeedUseCase`, `calendar_feed_range`, rango de 3 meses atras y 12 adelante),
  `infrastructure/calendar_feed_access_repository.py` (resuelve el token por hash y exige usuario,
  membresia y empresa activos).

## Reglas

- `R-TUR` (`docs/dominio/turno.md`) y `R-TAR` (`docs/dominio/tarifa.md`):
  entre otras R-TAR-10 y R-TAR-15.
- `R-MEM-13` (turnos de una membresia inactiva).
- Las lecturas de turnos (listados, resumen, informes, billing, parte diario)
  estan en casos de uso y API v2 (#232); el dashboard sigue en v1
  (`backend/crud.py`, `backend/routers/companies.py`): serie O4 (T3, T4).

## Puertos

- Expone: `WorkLogRepositoryPort`, `WorkLogQueryPort`, `DashboardCachePort`,
  `WorkLogSummaryCachePort` (adaptador `RedisDashboardCache`),
  `calculate_work_log`.
- Consume de otros contextos: `CompanyRepositoryPort` (company),
  `CompanyMemberRepositoryPort` (membership), `UserRepositoryPort` (access),
  excepciones (shared).

## Endpoints

- v2 (`backend/routers/v2/work_logs.py`): `POST /v2/work-logs`,
  `POST /v2/work-logs/bulk`, `PUT /v2/work-logs/{id}`,
  `POST /v2/work-logs/{id}/recalculate-preview`, `DELETE /v2/work-logs/{id}`.
  La autorizacion vive en el router.
- Pluses sin importe (#564, R-TAR-31): `backend/routers/v2/work_log_missing_extras.py`
  (`POST /v2/companies/{id}/members/{user_id}/work-logs/recalculate-missing-extras` y su `/preview`).
- Lecturas (#232): `backend/routers/v2/work_logs_read.py` (`GET /v2/work-logs`,
  `/summary`, `/reports`, `/billing-summary`) y `backend/routers/v2/daily_report.py`
  (`GET /v2/companies/{id}/daily-report`).

## Tests

```bash
cd backend && pytest tests/work_log/
```
