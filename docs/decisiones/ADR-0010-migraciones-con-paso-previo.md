# ADR-0010: Migraciones con paso previo de despliegue

Estado: Aceptada (2026-11-22). Procedimiento vigente; el detalle operativo
esta en [../operaciones/despliegue.md](../operaciones/despliegue.md)
(seccion "Migraciones con paso previo").

## Contexto

Algunas migraciones chocan con datos reales de produccion (nombres vacios,
turnos sin empresa, impuestos fuera de rango). Corregir datos dentro de la
migracion los esconde y no se puede revisar. Ademas, en produccion el servicio
`migrate` corre antes que `backend`, pero el contenedor de la release anterior
sigue sirviendo mientras tanto (`docker-compose.prod.yml`).

## Decision

- Antes de una migracion con riesgo de datos hay un script de reparacion
  idempotente en `backend/scripts/`, con `--dry-run` por defecto y `--apply`
  explicito. Es transaccional (un solo commit) y devuelve 0 si esta limpio, 2 si
  quedan decisiones manuales y 1 si falla.
- La migracion no repara: comprueba y aborta con `RuntimeError` si quedan datos
  sin arreglar, indicando cuantos y que script ejecutar. El DDL transaccional
  de PostgreSQL deja la BD intacta (salvo la excepcion de la actualizacion
  del 2026-11-29).
- Los ficheros de backup del script van fuera del repo y sin secretos; el script
  se niega a escribir dentro de el.
- Procedimiento de despliegue de un PR con migracion: backup de la BD
  (automatico desde #189), script, ensayo con copia anonimizada y despliegue. Todo comando de produccion lo
  ejecuta el usuario, nunca un agente.
- Ventana aceptada: durante los segundos en que corre `migrate`, el contenedor
  anterior sirve con el esquema ya cambiado y alguna peticion puede fallar. Por
  eso toda migracion debe ser compatible con el codigo anterior (anadir antes de
  quitar). Las que no lo pueden ser se despliegan fuera de horas de uso.
- Un PR con paso previo no se fusiona solo: `issue-work` no hace merge y deja la
  decision al usuario (`CLAUDE.md`, regla 3).

## Actualizacion (2026-11-29, #116)

Excepcion a "La migracion no repara": si la regla de reparacion ya esta
cerrada en el dominio y es determinista (no queda decision manual por dato),
la migracion la aplica ella misma en la misma transaccion y deja una entrada
de auditoria por registro cambiado. No aborta y no exige script previo. El
script de `backend/scripts/` se mantiene, opcional, para revisar en
`--dry-run` que cambiara. Motivo: el despliegue debe ser automatico (el unico
paso manual es fijar `IMAGE_TAG`). Lo mismo con una regla sin cerrar o con
decisiones por dato sigue la decision original (script y aborto). Primer caso:
`b7e1a0d10016_member_is_gross` (R-TAR-07). El backup previo automatico va
aparte.

## Actualizacion (2026-11-29, #189)

El backup previo deja de ser manual. `migrate` ejecuta
`backend/scripts/migrate_con_backup.sh`: si `alembic current` difiere de
`alembic heads`, hace `pg_dump -Fc`, lo valida con `pg_restore --list` y solo
entonces aplica `alembic upgrade head`; si falla el volcado, `migrate` falla y
`backend` no arranca. El entorno lo fija la variable explicita `DEPLOY_ENV`
(`prod` o `dev`), no la presencia de `BACKUP_DIR`. En produccion el volcado va
a `${BACKUP_DIR}/pre-migrate/` y no se borra; en dev es temporal en `/tmp` del
contenedor, se borra si la migracion termina bien y dev nunca monta la carpeta
de backups de produccion. Restaurar y hacer rollback siguen siendo manuales.
La frase "backup de la BD" del procedimiento de despliegue queda cubierta por
este mecanismo.

## Consecuencias

- La correccion de datos es visible, revisable y reversible.
- Cada migracion de riesgo cuesta un script, sus tests (SQLite, y marcador
  `postgres` para la migracion) y la revision de `database-reviewer`.
- Se acepta una ventana de errores de segundos en lugar de montar releases
  previas o divisiones en dos PR.
- Los ids P-/E7 de la tabla 4.1 que regulan datos concretos (por ejemplo,
  `repair_work_log_company.py`) quedan en `plan-implementacion-empresa.md`
  (eliminado, ver historial de git).
