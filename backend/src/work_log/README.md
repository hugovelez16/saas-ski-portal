# Contexto work_log (turnos, tarifa y calculo)

Responsabilidad: el turno (`work_logs`) y su importe: creacion de turno con
calculo de bruto y neto, tarifa por tipo, extras e impuestos, y la foto del
calculo (`calculation_snapshot`).

Estructura: `application/use_cases/create_work_log_use_case.py`,
`domain/entities/work_log.py`, `domain/ports/work_log_repository_port.py`,
`domain/errors.py`, `domain/services/work_log_calculation_service.py` (motor
unico de importes: `calculate_work_log`, al que delega
`crud.calculate_dynamic_work_log`, #230), `domain/value_objects/`
(`money`, `work_duration`, `rate_definition`, `tax_configuration`,
`calculation_snapshot`), `infrastructure/` (repositorio y mapper SQLAlchemy).

## Reglas

- `R-TUR` (`docs/dominio/turno.md`) y `R-TAR` (`docs/dominio/tarifa.md`):
  entre otras R-TAR-10 y R-TAR-15.
- `R-MEM-13` (turnos de una membresia inactiva).
- La mayor parte de R-TUR sigue en v1 (`backend/crud.py`,
  `backend/routers/work_logs.py`); su migracion es la de la serie O4.

## Puertos

- Expone: `WorkLogRepositoryPort`, `WorkLogCalculationService`.
- Consume de otros contextos: `CompanyRepositoryPort` (company),
  `CompanyMemberRepositoryPort` (membership), excepciones (shared).

## Endpoints

- Ninguno en v2 todavia. Los turnos se sirven en v1
  (`backend/routers/work_logs.py`).

## Tests

```bash
cd backend && pytest tests/work_log/
```
