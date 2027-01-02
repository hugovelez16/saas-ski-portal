# Turno

Prefijo: `R-TUR`. Tabla: `work_logs`. Modelo: `WorkLog` (`backend/models.py`).
Entidad de dominio: `backend/src/work_log/domain/entities/work_log.py`.

Un turno (work log, ver [glosario](../glosario.md)) es el trabajo de un usuario
en una empresa: tipo, fechas, horas e importes. De el salen el parte diario, el
panel y la billing basica. Las reglas de quien escribe segun el modo de empresa
estan en `acceso.md` (R-ACC-70 y R-ACC-71) y no se repiten. El calculo del
importe, las tarifas, los impuestos y la billing basica (pagina de facturacion y
costes) son de `tarifa.md` (`R-TAR`, #69). Lo historico esta en la seccion 6 de
`logica-negocio-empresa.md` (eliminado, ver historial de git); donde
contradiga a [revision-base.md](../producto/revision-base.md) manda este
fichero. Las reglas con origen S, T o P vienen de las decisiones de la revision de base
(2026-11-22).

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `id` | UUID | Si | Identificador |
| `user_id` | UUID | Si | Usuario del turno. No cambia al editar (R-TUR-02) |
| `company_id` | UUID | Si | Empresa del turno (aislamiento). NOT NULL; no cambia al editar (R-TUR-01, R-TUR-02) |
| `type` | texto | Si | Clave de `worklog_definitions` de la empresa (R-TUR-13) |
| `start_date`, `end_date` | fecha | Si | `inicio <= fin` y dentro del rango de R-TUR-11 |
| `start_time`, `end_time` | hora | No | Horas del turno; sin ellas el turno cubre el dia completo a efectos de solape |
| `duration` | numerico | No | Duracion en la unidad del tipo (horas, dias o fija) |
| `gross_amount`, `net_amount` | numerico | Si (R-TUR-16) | Importes guardados del turno, calculados al crear y al recalcular |
| `extra_data` | JSON | No | Extras dinamicos (`has_night`...), pluses activados (`opciones`), cantidad de los pluses por unidad (`cantidades`, R-TAR-20) y `group_id` del grupo |
| `description` | texto | No | Texto libre |
| `calculation_snapshot` | JSON | No | Copia de tarifas, definiciones e impuestos usados (R-TUR-19) |
| `created_at`, `updated_at` | fecha y hora | Si | Control |

Token del feed de calendario (tabla `calendar_feed_tokens`, modelo
`CalendarFeedToken`, entidad `backend/src/membership/domain/entities/calendar_feed_token.py`):

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `user_id`, `company_id` | UUID | Si | Membresia duena del token; clave primaria (R-ACC-97) |
| `token_hash` | texto | Si | SHA-256 del token; unico |
| `created_at` | fecha y hora | Si | Ultima creacion o regeneracion |

## Reglas

### Empresa y escritura

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-01 | Todo turno tiene `company_id` (NOT NULL). No existen turnos sin empresa: un turno que llega sin empresa responde 422 | Cerrado | 6.2, P2 |
| R-TUR-02 | Editar no cambia `company_id` ni `user_id` del turno: un valor distinto responde 422 | Cerrado | 6.2 |
| R-TUR-03 | Crear un turno exige membresia activa del usuario del turno en la empresa, tambien en turno propio, ajeno y en lote; si no la tiene responde 403 | Cerrado | 6.2, Repaso 2026-11-25 (ronda 2 4.1) |
| R-TUR-04 | Crear, editar y borrar turnos propios: lo que dicen R-ACC-70 (gestionada: el worker es espectador, 403) y R-ACC-71 (autonoma: el worker escribe los suyos) | Cerrado | S7, T1 |
| R-TUR-05 | Crear, editar y borrar turnos ajenos y crear en lote solo lo hacen PA y manager, de su empresa activa. El worker recibe 403 en ambos modos | Cerrado | 6.1, matriz |
| R-TUR-06 | `apply_to_group` solo lo usan PA y manager y actua solo sobre turnos de la misma empresa | Cerrado | 6.2, Repaso 2026-11-25 (ronda 2 4.2) |
| R-TUR-07 | El `group_id` lo genera el servidor al crear un turno para varios usuarios; el valor que mande el cliente se ignora | Cerrado | 6.2, Repaso 2026-11-25 (ronda 2 4.2) |
| R-TUR-08 | Durante una suplantacion no hay escrituras de turnos (403, R-ACC-66). R-ACC-53 esta retirada | Cerrado | P4 |
| R-TUR-09 | En una empresa suspendida todo lo de turnos esta bloqueado (403) salvo para el PA (R-ACC-19) | Cerrado | 6.1, 3.2 |

### Validaciones

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-10 | Las fechas cumplen `inicio <= fin`, con error 422 si no. La validacion vive primero en el backend; el frontend la replica para avisar antes de enviar | Cerrado | 6.2 |
| R-TUR-11 | Las fechas estan entre 2000-01-01 y hoy + 730 dias (el manager planifica), con error 422 fuera de ese rango | Cerrado | 6.2, P-12 |
| R-TUR-12 | Un tipo con unidad `days` exige fecha de inicio y de fin. Si faltan responde 422, no se guarda un importe 0 en silencio | Cerrado | revision-base, turnos por dias |
| R-TUR-13 | El tipo del turno existe en `worklog_definitions` de la empresa (#66). Un tipo inexistente responde 400 | Cerrado | 4.4, 6.2 |
| R-TUR-14 | Un turno sin tarifa aplicable (tarifa 0 o ausente) responde 400 con mensaje claro, que el frontend muestra. Ya no hay importe manual que lo evite | Cerrado | 6.2, S6, T2 |
| R-TUR-15 | Un identificador mal formado (UUID) responde 422, nunca 500 | Cerrado | 6.2, Repaso 2026-11-25 |

### Importes

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-16 | Cada turno guarda `gross_amount` y `net_amount`. No existe `price_type`. El calculo de ambos es de `R-TAR-*` (#69) y no se repite aqui | Cerrado | S3, T5 |
| R-TUR-17 | Los importes los fija el motor de calculo del servidor, nunca el cliente | Cerrado | S6 |
| R-TUR-18 | **Retirada (S6, T2, O23).** El importe manual y `allow_manual_amount` se eliminan por completo: no se crea ni se edita un turno con importe manual ni se mantiene compatibilidad de lectura (`count = 0` en produccion, 2026-11-25) | Retirada | S6, T2, O23, Repaso 2026-11-25 (ronda 2 4.3) |
| R-TUR-19 | Editar un turno sin cambiar tipo, horas ni fechas conserva el importe. Si cambian, se recalcula con las tarifas del `calculation_snapshot` del propio turno | Cerrado | 6.2, T3 |
| R-TUR-20 | "Recalcular" con la tarifa vigente es una accion explicita propia, no un efecto de editar | Cerrado | T3 |
| R-TUR-21 | Al cambiar de tipo o recalcular, el sistema avisa antes de guardar con el importe actual frente al nuevo, y exige confirmacion | Cerrado | T3 |
| R-TUR-22 | Unidad "libre" (precio obligatorio, fecha de inicio obligatoria con fin = inicio, horas opcionales): aplazada hasta que un cliente la pida (R-EMP-44) | Cerrado (aplazado) | S6, O18, Repaso 2026-11-25 |

### Solapes

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-23 | Dos turnos del mismo trabajador que se solapan estan permitidos: el backend crea el turno (201) y devuelve `warnings`, que el frontend muestra. Sin hora de inicio el turno empieza a las 00:00; sin hora de fin acaba al final del dia; los contiguos (fin == inicio) no solapan; editar un turno no lo solapa consigo mismo | Cerrado | 6.2, O3 |

### Listados, agregados y visibilidad

En estas reglas, "ver" significa que el servidor devuelve el dato (ronda 2, 4.1).

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-24 | `limit` de un listado de filas tiene un maximo de 2000, con 422 si se supera. El limite solo aplica a listados de filas | Cerrado | 6.2, P-12 |
| R-TUR-25 | Toda suma o metrica la calcula el backend sobre el rango completo, nunca el frontend sumando filas, tambien al cambiar de periodo. El bruto es la suma de `gross_amount`; el neto del periodo se calcula agrupando por trabajador y conjunto de impuestos efectivo (R-TAR-30) | Cerrado | 6.2, S3, Repaso 2026-11-25 (ronda 2 5.2) |
| R-TUR-26 | Los listados de filas devuelven el total de filas que cumplen el filtro (sin `skip` ni `limit`) en la cabecera `X-Total-Count` | Cerrado | 6.2 |
| R-TUR-27 | Los totales y el desglose incluyen a los miembros inactivos, marcados como inactivos | Cerrado | O6 |
| R-TUR-28 | El worker ve todos sus turnos. PA y manager ven los de toda su empresa activa. El worker no ve turnos ajenos salvo en el parte diario (R-TUR-31) | Cerrado | matriz, S8 |
| R-TUR-29 | El panel muestra siempre importe bruto y neto, sin elegir tipo de precio | Cerrado | S3 |
| R-TUR-30 | La billing basica (pagina de facturacion y costes) no se rige por este fichero: ver `R-TAR` (#69) | Cerrado | P17 |

### Parte diario

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-31 | El parte diario (modulo `worker_daily_report`) lista los miembros activos (y los inactivos con turno ese dia) y los turnos del dia de toda la empresa. El modulo se exige en backend (#70) | Cerrado | 8 (parte diario) |
| R-TUR-32 | PA y manager reciben los importes. El worker recibe descripcion, horas y tipo de los turnos ajenos, sin claves de importe y sin poder abrir el detalle (R-ACC-62, R-ACC-78) | Cerrado | S8 |

### Aplazado

| ID | Regla | Estado | Origen |
|---|---|---|---|
| R-TUR-33 | Aprobacion de turnos y cierre de periodo: aplazados hasta que un cliente lo pida, sin estados nuevos | Cerrado (aplazado) | 6.2, 10, O24, Repaso 2026-11-25 |
| R-TUR-34 | Aceptacion de turnos en empresa gestionada: aplazada hasta que un cliente lo pida. Cantidad editable de cada plus por unidad en el turno: implementada segun R-TAR-20 (`extra_data.cantidades`); cambiarla recalcula el importe con el snapshot del turno (R-TUR-19) y editar otros campos lo conserva. Una edicion que envia `extra_data` sin `cantidades` en un turno que las tenia cuenta como cambio: se recalcula con la duracion | Cerrado (aceptacion aplazada) | S7, S5, O24, Repaso 2026-11-25, #548 |

### Feed de calendario (iCal)

Token, autenticacion, 404 uniforme, rango y campos expuestos: R-ACC-97 a R-ACC-100.
Auditoria del token: R-AUD-33 y R-AUD-34.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TUR-35 | El feed incluye todo turno que toque el rango de R-ACC-98, aunque empiece antes o acabe despues; si el dia no existe en el mes de destino, el limite es el ultimo dia de ese mes | Confirmar | #128 | `backend/src/work_log/application/use_cases/get_calendar_feed.py:calendar_feed_range` |
| R-TUR-36 | Cada turno es un `VEVENT` con `UID` estable `<id del turno>@saas-ski-portal` | Confirmar | #128 | `backend/src/work_log/domain/services/icalendar_serializer.py:serialize_calendar` |
| R-TUR-37 | Un turno con hora de inicio sale en hora de `Europe/Madrid`; sin hora de fin el evento no lleva `DTEND` | Confirmar | #128 | `backend/src/work_log/domain/services/icalendar_serializer.py:serialize_calendar` |
| R-TUR-38 | Un turno sin hora de inicio sale como evento de dia completo desde `start_date` hasta `end_date` incluido | Confirmar | #128 | `backend/src/work_log/domain/services/icalendar_serializer.py:serialize_calendar` |
| R-TUR-39 | El feed responde 200 con 5000 eventos como maximo: conserva los turnos de inicio mas reciente y omite el resto sin aviso | Confirmar | #128 | `backend/src/work_log/application/use_cases/get_calendar_feed.py:CALENDAR_FEED_MAX_EVENTS` |
| R-TUR-40 | Consultar el estado del token sin tener ninguno responde 200 con `active = false` | Confirmar | #128 | `backend/src/membership/application/use_cases/get_calendar_feed_token_status.py:GetCalendarFeedTokenStatusUseCase` |
| R-TUR-41 | Revocar el token sin tener ninguno responde 404 | Confirmar | #128 | `backend/src/membership/application/use_cases/revoke_calendar_feed_token.py:RevokeCalendarFeedTokenUseCase` |
| R-TUR-42 | Desactivar al usuario, la membresia o la empresa no borra el token: al reactivarlos, la misma URL vuelve a funcionar | Confirmar | #128 | `backend/src/work_log/infrastructure/calendar_feed_access_repository.py:SqlAlchemyCalendarFeedAccessRepository.resolve` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Crear turno para un usuario sin membresia activa en la empresa | 403 | R-TUR-03 |
| Worker de empresa gestionada crea su propio turno | 403 | R-TUR-04 |
| Manager edita un turno de otra empresa | 403 | R-TUR-05 |
| PUT con `company_id` o `user_id` distinto del guardado | 422 | R-TUR-02 |
| Turno por dias sin fecha de fin | 422, no un importe 0 | R-TUR-12 |
| `end_date` anterior a `start_date`, o fecha en el ano 2062 | 422 | R-TUR-10, R-TUR-11 |
| Tipo con `base_rate` 0 | 400 | R-TUR-14 |
| Editar solo la descripcion de un turno | El importe no cambia | R-TUR-19 |
| Turno que solapa con otro del mismo trabajador | 201 con `warnings` | R-TUR-23 |
| `limit=5000` en un listado | 422 | R-TUR-24 |
| Peticion con importe manual | No existe importe manual; el servidor calcula siempre el importe | R-TUR-17, R-TUR-18 |
| Worker con el modulo abre el detalle de un turno ajeno | No hay detalle, solo descripcion, horas y tipo | R-TUR-32 |
| PA suplantando a un worker crea un turno | 403 de solo lectura | R-TUR-08 |
| Feed con un token de formato no valido | 404, igual que un token desconocido | R-ACC-98 |
| Feed con token de una empresa suspendida | 404, no 403 | R-ACC-98 |
| Feed de una membresia sin turnos en el rango | 200 con un calendario sin eventos | R-TUR-35 |
| Turno de dia completo del 3 al 5 de enero | Evento de dia completo con `DTEND` el 6 | R-TUR-38 |
| Revocar dos veces el token | 204 y despues 404 | R-TUR-41 |

## Relacion con otras entidades

- Acceso (`R-ACC`): R-ACC-19, 62, 66, 70, 71 y 78 se enlazan, no se repiten.
- Empresa (`R-EMP`): `worklog_definitions` define los tipos (R-EMP-43, R-EMP-44).
- Membresia (`R-MEM`): la membresia activa condiciona crear (R-TUR-03).
- Tarifa (`R-TAR`): importes, impuestos y billing basica.
- Modulo (`R-MOD`): `worker_daily_report`.
- Auditoria (`R-AUD`): no se auditan los turnos en general (R-AUD-27, O21).

## Codigo

Estado frente al codigo. Las filas pendientes son las unicas diferencias y llevan
issue de seguimiento:

| Regla | Hoy en el codigo | Codigo |
|---|---|---|
| R-TUR-01 | `work_logs.company_id` es `nullable=True` en `backend/models.py`; el schema `WorkLogCreateIn` ya exige empresa, pero `backend/routers/v2/work_logs.py:_authorize_work_log_write` aun tiene la rama de turno sin empresa | pendiente de implementar (issue de seguimiento) |
| R-TUR-14, R-TUR-18 | `amount` y `net_amount` como entrada (hoy `WorkLogCreateIn` y `WorkLogBulkCreateIn`), `keep_manual_amount` y el 409 `manual_amount_choice` ya no existen en el backend (`backend/src/work_log/` y `routers/v2/work_logs.py` calculan el importe siempre desde tarifa e impuestos) ni en `frontend/src/` (comprobado en #235) | implementado |
| R-TUR-08 | `backend/access_policy.py:assert_impersonation_read_only`, aplicado en `backend/auth.py` a toda peticion autenticada: una escritura suplantando responde 403 | Implementado |
| R-TUR-12 | `src/work_log/domain/value_objects/work_duration.py:compute_duration` lanza `MissingWorklogDatesError` en unidad `days` sin fechas; los schemas de alta de `routers/v2/work_log_schemas.py` ya exigen `start_date` y `end_date` | Implementado |
| R-TUR-02 a R-TUR-09 | Autorizacion de escritura (rol, empresa suspendida, anti-enumeracion) en `routers/v2/work_logs.py` (`_authorize_work_log_write`, `_work_log_not_found`) con `routers/deps.py:authorize` y `access_policy.py:can_write_work_log`; membresia activa, `group_id` del servidor y `apply_to_group` por empresa en `src/work_log/application/use_cases/` (`create_work_log.py`, `create_work_log_bulk.py`, `update_work_log.py`) y `src/work_log/infrastructure/work_log_repository.py` (#231) | Implementado |
| R-TUR-10, R-TUR-11, R-TUR-15 | `src/work_log/domain/value_objects/worklog_dates.py:validate_worklog_dates` en `routers/v2/work_log_schemas.py`; `compute_updated_values.py:check_update_dates` en la edicion (#231) | Implementado |
| R-TUR-13, R-TUR-14, R-TUR-16, R-TUR-17 | `src/work_log/domain/services/work_log_calculation_service.py:calculate_work_log`, llamado desde los casos de uso de alta y desde `compute_updated_values.py`; `resolve_worklog_type_def`, del mismo fichero, rechaza con 400 un tipo inexistente (#231) | Implementado |
| R-TUR-19 a R-TUR-21 | `src/work_log/application/use_cases/compute_updated_values.py`, `update_work_log.py` y `preview_work_log_recalculation.py` (`POST /v2/work-logs/{id}/recalculate-preview`); confirmacion en `frontend/src/components/work-log/recalculate-confirm-dialog.tsx` (#231) | Implementado |
| R-TUR-23 | `src/work_log/application/use_cases/write_common.py:overlap_warnings` y `src/work_log/domain/services/overlap.py:find_overlaps` | Implementado |
| R-TUR-24, R-TUR-26 | `Query(100, ge=1, le=2000)` y `X-Total-Count` en `read_work_logs` | Implementado |
| R-TUR-32 | `routers/v2/daily_report.py:read_daily_report` (`GET /v2/companies/{id}/daily-report`) con `DailyReportFullOut` y `DailyReportWorkerOut` (`routers/v2/work_log_read_schemas.py`) y `src/work_log/application/use_cases/get_daily_report.py` | Implementado |
