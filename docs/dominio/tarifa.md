# Tarifa

Prefijo: `R-TAR`. Tabla: `company_members` (columna `rates_config`). Modelo: `CompanyMember` (`backend/models.py`).
Valores de dominio: `backend/src/work_log/domain/value_objects/rate_definition.py`, `tax_configuration.py` y
`calculation_snapshot.py`; motor (unico, #230): `backend/src/work_log/domain/services/work_log_calculation_service.py`
(`calculate_work_log`, que usan los casos de uso de escritura de turnos (#231), y `WorkLogCalculationService.calculate`, que
comparten el mismo nucleo `_liquidate`).

La tarifa ([glosario](../glosario.md)) es el precio de un miembro por tipo de turno. Con los impuestos de la
empresa y el bruto o neto del miembro da el importe de cada turno (liquidacion). Este fichero recoge tambien la
billing basica (la pagina de facturacion y costes), que solo suma esos importes. El contrato de `tax_config`, de
`worklog_definitions` y de `settings` es de [empresa.md](empresa.md) (R-EMP-34 a R-EMP-36, R-EMP-40 y R-EMP-45 a
R-EMP-47) y no se copia. Quien escribe turnos y tarifas segun el modo de empresa esta en
[acceso.md](acceso.md) y se enlaza.

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `company_members.rates_config` | JSONB | No | Tipo de turno -> tarifa (R-TAR-01) |
| `base_rate` | numerico | Si | Precio por hora, por dia o fijo, segun la unidad del tipo; >= 0 y finito |
| `company_members.is_gross` | bool | Si | Bruto o neto del miembro, uno para todos sus tipos (R-TAR-05); por defecto `false` |
| `tax_overrides` | JSON | No | Nombre de impuesto -> tasa 0 a 1, o `null` (no sustituye); hoy por tipo, dentro de cada entrada |
| `extras` | JSON | No | Plus -> `value` (>= 0), solo el importe, para las `options` del tipo; hoy por tipo, dentro de cada entrada. El modo de calculo no va aqui (R-TAR-17) |
| `companies.worklog_definitions[tipo].options` | JSON | No | Lista de pluses del tipo: `{ name, per_unit }`, con `name` de 1 a 50 caracteres y `per_unit` (bool, por defecto `false`) |
| `companies.settings.default_is_gross` | bool | No | Valor de `is_gross` que se copia a los miembros nuevos (R-EMP-46) |
| `work_logs.gross_amount`, `net_amount` | numerico | Si | Importes guardados de cada turno (R-TUR-16) |
| `work_logs.calculation_snapshot` | JSON | No | Tarifas, extras e impuestos usados al calcular (R-TAR-15) |

## Reglas

### Tarifa por miembro y tipo

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-01 | La tarifa vive solo en `company_members.rates_config`, por miembro y tipo de turno. No hay otra tabla ni otro sitio de tarifa | Cerrado | revision-base 2; 7 | `backend/models.py:CompanyMember` |
| R-TAR-02 | `base_rate` es >= 0 y finito (sin NaN ni infinito). Su unidad la da el tipo: por hora, por dia o fijo | Cerrado | 4.4 | `backend/contracts.py:RateEntry` |
| R-TAR-03 | `rates_config` admite como maximo 50 tipos y 65536 bytes de JSON; si se supera, el servidor rechaza el cambio | Cerrado | 4.4 | `backend/contracts.py:RatesConfig` |
| R-TAR-04 | Una tarifa nueva solo se guarda para una clave que exista en `worklog_definitions` de la empresa (R-EMP-40); si un tipo se desactiva sus tarifas se conservan, y si se borra (solo sin turnos, R-EMP-41) se borran con el | Cerrado | 4.4, #66, Repaso 2026-11-25 (ronda 2 2.4) | `set_member_rates.py` (`MSG_UNKNOWN_SHIFT_TYPE`) |

### Bruto o neto

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-05 | Cada miembro tiene un unico ajuste bruto o neto (`is_gross`), igual para todos sus tipos de turno | Cerrado | S2, #116 | `backend/models.py:CompanyMember.is_gross`; calculo: `rate_definition.py:RateDefinition.from_dict` y `work_log_calculation_service.py:calculate_work_log` (`is_gross` del miembro) |
| R-TAR-06 | Al dar de alta un miembro se le copia `companies.settings.default_is_gross`. Cambiar ese valor despues no modifica a los miembros que ya existen | Cerrado | S2, R-EMP-46, Repaso 2026-11-25, #116 | `add_member.py` y `accept_invitation.py` |
| R-TAR-07 | En la migracion de `is_gross` (de `RateEntry` a uno por miembro, #116), si un miembro tiene tipos mezclados pasa a `companies.settings.default_is_gross` y se registra un `member.rates_changed` con el valor anterior, el nuevo y el motivo; el PA lo revisa en la auditoria (el manager no tiene acceso, R-AUD-06) y avisa al manager si hace falta. La propia migracion aplica esta reparacion (el script la permite revisar antes en modo consulta) y borra el campo antiguo de cada entrada | Cerrado | S2, O17, Repaso 2026-11-25, triaje #116 (2026-11-28) | `backend/scripts/repair_member_is_gross.py`; `backend/migrations/versions/b7e1a0d10016_member_is_gross.py` |

### Impuestos del miembro

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-08 | En empresa gestionada el miembro no toca impuestos y solo existen los de la empresa (R-ACC-74). En empresa autonoma cambia los porcentajes de los impuestos de la empresa (0 a 1 o `null`) y puede crear impuestos propios con nombre nuevo (solo aplican a sus turnos). Si la empresa pasa a gestionada, se conservan pero el miembro deja de editarlos; el manager decide si los quita | Cerrado | S4, O9, Repaso 2026-11-25 (D5) | valor: `backend/contracts.py:validate_tax_overrides`; nombres segun modo: pendiente de implementar (issue de seguimiento) |
| R-TAR-09 | Los impuestos efectivos son los de la empresa mas los overrides del miembro con valor. Para la misma clave manda el miembro, tambien con 0 | Cerrado | O9, S4 | `backend/contracts.py:resolve_taxes` |
| R-TAR-10 | Una empresa sin impuestos (`tax_config: {}`, R-EMP-36) liquida sin deducciones: bruto y neto salen iguales. El seed no trae impuestos (R-EMP-37) | Cerrado | revision-base 8 ("Seed") | `backend/src/work_log/domain/value_objects/tax_configuration.py` |

### Liquidacion de un turno

Sea `S` la suma de las tasas efectivas (R-TAR-09). Duracion: horas o dias del turno.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-11 | Importe base: con unidad por hora o por dia, duracion x `base_rate`; con unidad fija, `base_rate` | Cerrado | 7 | `work_log_calculation_service.py:_liquidate` (lo comparten `calculate_work_log` y `WorkLogCalculationService.calculate`) |
| R-TAR-12 | Con tarifa bruta: bruto = base + extras; neto = bruto x (1 - S) | Cerrado | S2, S3 | `work_log_calculation_service.py:_liquidate` (lo comparten `calculate_work_log` y `WorkLogCalculationService.calculate`) |
| R-TAR-13 | Con tarifa neta no se deduce nada: neto = base + extras; bruto = neto / (1 - S) si `S` < 1, y bruto = neto si `S` >= 1 (`S` nunca supera 1 al guardar, R-TAR-16) | Cerrado | S2, S3, O28, Repaso 2026-11-25 | `work_log_calculation_service.py:_liquidate` (lo comparten `calculate_work_log` y `WorkLogCalculationService.calculate`) |
| R-TAR-14 | Cada importe se calcula con decimales exactos (nunca coma flotante) y se redondea a 2 decimales, con la mitad hacia arriba | Cerrado | 7, Repaso 2026-11-25 (ronda 2 5.2) | `work_log_calculation_service.py:_liquidate` y `money.py:round_cents` (`Decimal` y `ROUND_HALF_UP`; `float` solo al serializar el resultado) |
| R-TAR-15 | Cada turno guarda `gross_amount` y `net_amount` (R-TUR-16) y un `calculation_snapshot` con la tarifa, los extras y los impuestos usados | Cerrado | S3, T5 | `work_log_calculation_service.py:calculate_work_log` (snapshot persistido, version `2.3-free-taxes`); `backend/src/work_log/domain/value_objects/calculation_snapshot.py` |
| R-TAR-16 | Se rechaza guardar impuestos (de empresa o de miembro) si la suma de tasas efectivas supera 1 (100 %). El editor de impuestos muestra la suma de los porcentajes y avisa si pasa del 100 % | Cerrado | R-TAR-12, O28, Repaso 2026-11-25 (ronda 2 5.3) | pendiente de implementar (issue de seguimiento): `backend/contracts.py:TaxConfig` solo acota cada tasa |
| R-TAR-30 | El servidor calcula siempre los totales de cualquier periodo (tambien al cambiar de periodo en la vista): agrupa los turnos por trabajador y por conjunto de impuestos efectivo, suma el bruto de cada grupo, aplica la retencion una sola vez y redondea; el total neto del periodo es la suma de esos netos. El `net_amount` de cada turno queda como orientativo | Cerrado | Repaso 2026-11-25 (ronda 2 5.2) | Dashboard: `backend/src/work_log/domain/services/dashboard_period_block.py`, `dashboard_workers_block.py` (usan `grouped_net_total.py`). Billing: pendiente de implementar (issue de seguimiento): hoy se suma `net_amount` turno a turno |

### Pluses

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-17 | Un plus es una opcion (`options`) del tipo de turno con su modo de calculo, igual para todos los miembros: importe fijo por turno, o por unidad del tipo (valor x duracion, o x la cantidad fijada en el turno segun R-TAR-20) si `per_unit` es true. El miembro solo fija el importe (`extras[plus].value`); un `per_unit` en sus `extras` se ignora. Un plus activado en el turno que ya no esta en las `options` del tipo se suma como fijo. Los turnos ya guardados conservan el calculo con el que se hicieron (R-TAR-15), tambien al editar sus horas o fechas: si su `calculation_snapshot` es anterior a este cambio, el modo sale de los `extras` del propio snapshot (R-TUR-19) | Cerrado | S5, decision 2026-12-25 (#484) | `backend/contracts.py:WorklogOption`; `work_log_calculation_service.py:per_unit_options`, `snapshot_type_def` y `_liquidate` (lo comparten `calculate_work_log` y `WorkLogCalculationService.calculate`); `backend/migrations/versions/b7e1a0d1001f_worklog_options_per_unit.py` |
| R-TAR-18 | Solo se suman los pluses que el turno tiene activados en sus opciones | Cerrado | S5 | `work_log_calculation_service.py:calculate_work_log` (`opciones`); aviso de plus marcado sin importe: `work_log_calculation_service.py:missing_extra_rates` (snapshot `missing_extras`) y `write_common.py:missing_extra_warnings` (#554) |
| R-TAR-19 | Guardar tarifas nunca borra lo que la pantalla de edicion no toca (extras y overrides de otros tipos); la pantalla del miembro lleva solo el importe de cada plus e indica su modo de calculo, que se edita en el tipo de turno (R-TAR-17) | Cerrado | S5, decision 2026-12-25 (#484) | `frontend/src/components/rates/extras-fields.tsx`; en el servidor, pendiente de implementar (issue de seguimiento): `set_member_rates.py` guarda el `rates_config` recibido completo |
| R-TAR-20 | Cada plus por unidad activado en el turno admite una cantidad propia (`extra_data.cantidades[plus]`, p. ej. nocturnidad = dias - 1): su importe es valor x cantidad, con `Decimal` y redondeo de R-TAR-14. Sin cantidad se usa la duracion del turno, como antes; los turnos ya guardados no cambian (R-TUR-19). La cantidad es un numero (decimales admitidos, no booleano), finito, entre 0 y 1000, con 50 pluses como maximo; otro valor responde 422. La cantidad de un plus fijo, no activado o que no es del tipo se ignora. El cliente envia la cantidad, nunca el importe (R-TUR-17). El snapshot guarda por plus el modo, el precio unitario, la cantidad y el importe (`calculations.extras_detail`, R-TAR-15), y el ticket muestra `Plus <nombre>: <cantidad> x <precio> = <total>` o `Plus <nombre>: fijo <importe>`; los snapshots anteriores conservan sus lineas | Cerrado | S5, O24, Repaso 2026-11-25, decision 2026-12-26 (#548) | `backend/src/work_log/domain/services/plus_extras.py:plus_quantities` y `liquidate_extras` (los usa `work_log_calculation_service.py:_liquidate`); `routers/v2/work_log_schemas.py:validate_plus_quantities`; `compute_updated_values.py:recalc_inputs_changed`; `frontend/src/components/work-log/work-log-form.tsx` |

### Retiradas

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-21 | **Retirada.** El importe manual (y `allow_manual_amount`) se elimina por completo: la liquidacion sale siempre de tarifa e impuestos (`count = 0` en produccion, R-TUR-18) | Retirada | S6, T2, O23, Repaso 2026-11-25 (ronda 2 4.3) | implementado: ya no existe en el codigo (ni `manual_override` ni `allow_manual_amount` en `backend/` ni en `frontend/src/`; comprobado en #235) |
| R-TAR-22 | **Retirada.** `price_type` ya no existe: el panel muestra siempre bruto y neto, sustituida por R-TAR-15 | Retirada | S3, T5 | implementado: `price_type` ya no se usa en el codigo de la aplicacion (`backend/src/`, `backend/routers/`, `backend/contracts.py` ni `frontend/src/`) |

### Acceso y trazabilidad

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-23 | Quien edita tarifa, bruto o neto e impuestos propios y quien las ve: R-ACC-70 y R-ACC-71 (edicion segun el modo de empresa) y R-ACC-58 (lectura de las de todos). No se repiten | Cerrado | P7, S7 | `backend/access_policy.py:can_edit_member_rates` |
| R-TAR-24 | No hay historial de tarifas: cada cambio queda en `audit_logs` con valor anterior y nuevo (R-AUD), y cada turno conserva su `calculation_snapshot` | Cerrado | 7 | `set_member_rates.py` (`AuditAction.MEMBER_RATES_CHANGED`) |
| R-TAR-31 | Los turnos guardados con un plus marcado sin importe (R-TAR-18) se recalculan solo con una accion explicita, por miembro y rango de fechas (turnos que solapan el rango, 366 dias como maximo), con vista previa del importe actual y el nuevo. Se conservan la tarifa base, los pluses ya sumados, el bruto/neto y los impuestos del `calculation_snapshot`; solo se incorpora el importe vigente del plus que faltaba. El modo por unidad sale de la definicion del snapshot y, si no consta (R-TAR-17), del tipo vigente. Un turno cuyos pluses siguen sin importe no cambia y se cuenta como pendiente. La ejecuta quien puede editar las tarifas del miembro (R-TAR-23), con membresia activa (R-TUR-03), y cada turno cambiado se audita (R-AUD-36) | Cerrado | #564 | `backend/src/work_log/application/use_cases/recalculate_missing_extras.py`; `backend/src/work_log/domain/services/missing_extras_recalculation.py`; `backend/routers/v2/work_log_missing_extras.py` |

### Billing basica

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-TAR-25 | La billing basica (pagina de facturacion y costes) no es un modulo: la ven PA y manager de la empresa activa; el worker no. La retirada del modulo `billing` es de #70 | Cerrado | P17, matriz de permisos | `backend/routers/v2/work_logs_read.py:get_billing_summary` (`GET /v2/work-logs/billing-summary`, manager) y `backend/src/work_log/application/use_cases/get_billing_summary.py`; modulo `billing`: pendiente de implementar (issue de seguimiento) |
| R-TAR-26 | Muestra, por miembro y tipo de turno, en un rango de fechas: horas, dias distintos, numero de turnos, total bruto y total neto | Cerrado | S3, T5 | `backend/migrations/versions/7d19bd7c379c_add_get_billing_summary_function.py` |
| R-TAR-27 | El total bruto del periodo es la suma de `gross_amount`; el total neto se calcula en el servidor agrupando por trabajador y conjunto de impuestos efectivo (R-TAR-30). No se recalcula con la tarifa vigente ni se elige tipo de precio | Cerrado | S3, T5, R-TUR-25, Repaso 2026-11-25 (ronda 2 5.2) | Dashboard: `backend/src/work_log/application/use_cases/get_dashboard_summary.py`. Billing: `get_billing_summary` (hoy suma `net_amount` turno a turno: pendiente de implementar) |
| R-TAR-28 | Entran los turnos cuyo rango de fechas solapa con el rango consultado, con su importe completo (no se reparte por dias) | Cerrado | 7, Repaso 2026-11-25 | `get_billing_summary` (`end_date >= s_date AND start_date <= e_date`) |
| R-TAR-29 | La billing basica incluye a los miembros inactivos en el periodo consultado, marcados como inactivos (alineado con R-TUR-27 y O6) | Cerrado | O6, R-TUR-27, O27, Repaso 2026-11-25 | implementado: `backend/migrations/versions/b7e1a0d10012_update_get_billing_summary_tax_groups_and_inactive.py` (`get_billing_summary` incluye a los inactivos con turnos en el periodo y devuelve `is_active`); marca en `frontend/src/components/manager/billing-table.tsx` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Empresa sin impuestos, tarifa bruta | Bruto y neto iguales | R-TAR-10 |
| Tarifa neta con impuestos que suman 100 % | Bruto igual al neto (mas de 100 % se rechaza al guardar) | R-TAR-13, R-TAR-16 |
| Override con la clave de un impuesto de empresa y valor 0 | Ese impuesto no se deduce a ese miembro | R-TAR-09 |
| Override `null` | No sustituye al de la empresa | R-TAR-09 |
| Override con un nombre que no esta en la empresa | Rechazado en empresa gestionada (R-ACC-74); permitido como impuesto propio en empresa autonoma | R-TAR-08 |
| Tarifa para un tipo que no existe en la empresa | Rechazada | R-TAR-04 |
| Mas de 50 tipos en `rates_config` | Rechazado | R-TAR-03 |
| Peticion con importe manual | No existe importe manual; el servidor calcula siempre el importe | R-TAR-21 |
| Worker pide la billing basica | Sin acceso | R-TAR-25 |
| Empresa suspendida (`is_active = false`) | Manager y worker reciben 403 tambien en billing (R-EMP-24) | R-TAR-25 |

## Ejemplos de liquidacion

Verificados con `cd backend && pytest tests/work_log/test_work_log_calculation_service.py -q`: 10 passed.

| Caso | Calculo | Test |
|---|---|---|
| 2 h x 20 EUR neto, IRPF 15 % | Neto 40,00; bruto 40 / (1 - 0,15) = 47,06 | `test_calculate_hourly_rate_net_to_gross` |
| 3 dias x 100 EUR bruto, transporte 10 EUR por dia, dietas 15 EUR fijo, IRPF 10 % y Seguridad Social 5 % | Base 300 + extras 45 = bruto 345,00; neto 345 x (1 - 0,15) = 293,25 | `test_calculate_daily_rate_gross_to_net_with_extras` |
| Override de IRPF a 30 % sobre empresa al 15 %, 2 h x 100 EUR bruto | Bruto 200; neto 200 x 0,70 = 140 | `backend/tests/routers/test_tax_calculation.py:test_member_override_with_same_key_wins_over_company` |

## Relacion con otras entidades

- Empresa ([empresa.md](empresa.md)): aporta `tax_config`, `worklog_definitions` y `default_is_gross`.
- Membresia ([membresia.md](membresia.md)): `rates_config` es una columna de `company_members`.
- Turno ([turno.md](turno.md)): guarda los importes (R-TUR-16) y decide cuando se recalcula (R-TUR-19 a R-TUR-21). La unidad "libre" y su precio estan en R-TUR-22 y R-EMP-44 (O18): se tratan segun el bruto o neto del miembro y no se redefinen aqui.
- Acceso ([acceso.md](acceso.md)): R-ACC-58, R-ACC-70, R-ACC-71 y R-ACC-74.
- Auditoria ([auditoria.md](auditoria.md)): el evento `member.rates_changed`.
