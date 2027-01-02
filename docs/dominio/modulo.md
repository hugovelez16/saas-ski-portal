# Modulo

Prefijo: `R-MOD`. Tablas: `app_modules` y `module_subscriptions`. Modelos: `AppModule` y
`ModuleSubscription` (`backend/models.py`).

Un [modulo](../glosario.md) es una funcionalidad de pago del catalogo de la plataforma. Una
[suscripcion](../glosario.md) lo asigna a una empresa. Este fichero sustituye a la seccion 8 de
`logica-negocio-empresa.md` (eliminado, ver historial de git); donde contradiga a
[revision-base.md](../producto/revision-base.md) (P9, P10, P17, S9) manda este.

Las reglas de acceso se enlazan, no se repiten (`acceso.md`): R-ACC-19 (empresa suspendida),
R-ACC-24 (guardia de modulo) y R-ACC-78 (parte diario del worker). "Billing basico" (pagina de
facturacion y costes) no es un modulo: sus reglas estan en `R-TAR`.

## Campos

`AppModule` (catalogo):

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `id` | UUID | Si | Identificador |
| `code_name` | texto | Si | Codigo unico del modulo (`worker_daily_report`, `reports`) |
| `name` | texto | Si | Nombre para mostrar |
| `description` | texto | No | Descripcion |
| `is_active` | booleano | Si | Si es false no se puede contratar ni cuenta como valido. Por defecto true |
| `target_scope` | texto | No | **Retirada (R-MOD-18).** Ya no existe en el modelo ni en la base de datos |
| `price_monthly` | decimal | No | **Retirada (R-MOD-18).** Ya no existe en el modelo ni en la base de datos |

`ModuleSubscription`:

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `id` | UUID | Si | Identificador |
| `module_id` | UUID | Si | Modulo contratado |
| `company_id` | UUID | Si | Empresa suscrita (aislamiento) |
| `user_id`, `scope` | UUID, enum | No | **Retiradas (R-MOD-17).** Solo hay suscripciones de empresa |
| `status` | enum | Si | `active`, `trial`, `cancelled` o `expired`; por defecto `active` |
| `expires_at` | fecha y hora | No | Vencimiento; nulo = no vence |
| `notes` | texto | No | Notas del PA (por ejemplo, motivo o referencia de pago) |
| `created_at`, `updated_at` | fecha y hora | No | Alta y ultima modificacion |

## Reglas

### Catalogo

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-MOD-01 | `code_name` es unico en el catalogo; crear un modulo con un `code_name` existente es un error | Cerrado | 8 | `backend/models.py:AppModule`, `backend/src/module/application/use_cases/create_module.py:CreateModuleUseCase` (responde 400) |
| R-MOD-02 | Solo el PA crea y edita modulos del catalogo; el manager y el worker reciben 403 | Cerrado | 8, matriz de revision-base.md | `backend/routers/v2/admin/modules.py` (guardia `deps.require_platform_admin` en la entrada del router) |
| R-MOD-03 | Los modulos vendidos y vigentes son dos: `worker_daily_report` (con `name` y `description` de "Cuadrante compartido" en el catalogo) e Informes (`reports`). El modulo de notificaciones push (`push_notifications`) se da de alta en el catalogo activo por la migracion `5a8e2c1f9d07` (#98), sin precio y suscrito a todas las empresas existentes (R-MOD-17) | Cerrado | P17, O26, Repaso 2026-11-25; `planes-y-precios.md`; #98 | `backend/migrations/versions/2314c15d1a0f_seed_default_modules.py`, `0fb22f01dd7d_seed_billing_and_reports_modules.py`, `5a8e2c1f9d07_push_notifications_module.py` |
| R-MOD-04 | `billing` no es un modulo del catalogo hasta el billing avanzado (O11); se retira del catalogo y del menu | Cerrado | P17 | menu retirado en `frontend/src/app/(app)/layout.tsx`; implementada: la migracion `backend/migrations/versions/b7e1a0d10015_catalog_cleanup_and_company_only_subs.py` elimina `billing` del catalogo y sus suscripciones (la migracion `0fb22f01dd7d` que lo sembraba queda como historico) |
| R-MOD-05 | Un modulo con `is_active = false` no vale como modulo contratado y no se puede suscribir | Cerrado | 8, Repaso 2026-11-25 | `backend/src/module/infrastructure/module_repository.py:company_has_live_module_sync` (ignora el inactivo), `backend/src/module/application/use_cases/create_subscription.py:CreateSubscriptionUseCase` y `update_subscription.py:UpdateSubscriptionUseCase` (400 al suscribir o reactivar un modulo inactivo) |
| R-MOD-06 | Cualquier usuario verificado lista el catalogo activo; solo el PA ve tambien los inactivos | Cerrado | 8, Repaso 2026-11-25 | `backend/routers/v2/modules.py:list_modules` (`GET /api/v2/modules`) |

### Suscripciones

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-MOD-07 | Una suscripcion une una empresa y un modulo, con `status`, `expires_at` (opcional) y `notes` | Cerrado | 8, P10 | `backend/models.py:ModuleSubscription` |
| R-MOD-08 | Solo el PA crea, cambia o cancela suscripciones; el manager y el worker reciben 403 | Cerrado | 8, matriz | `backend/routers/v2/admin/modules.py` (`POST` y `PUT /api/v2/admin/modules/subscriptions`) |
| R-MOD-09 | Cancelar una suscripcion es pasarla a `cancelled`; el registro se conserva | Cerrado | 8, Repaso 2026-11-25 | implementada: `backend/routers/v2/admin/modules.py` (`PUT /api/v2/admin/modules/subscriptions/{sub_id}`, sin ruta `DELETE`), `backend/src/module/application/use_cases/update_subscription.py:UpdateSubscriptionUseCase` |
| R-MOD-10 | El manager lista solo las suscripciones de su empresa activa (sin datos de usuario) y no las modifica | Cerrado | 8, matriz | `backend/routers/v2/modules.py:list_subscriptions` (`GET /api/v2/modules/subscriptions`, `SubscriptionManagerOut`) |
| R-MOD-11 | Una suscripcion `active` o `trial` y no vencida es vigente; `cancelled`, `expired` o con `expires_at` pasado no valen | Cerrado | 8 | `backend/src/module/domain/entities/module_subscription.py` (`LIVE_SUBSCRIPTION_STATUSES`, `ModuleSubscription.is_live`) |
| R-MOD-12 | Crear o reactivar una suscripcion `active` o `trial` de la misma empresa y modulo que otra vigente responde 409 | Cerrado | 8 | `backend/src/module/application/use_cases/create_subscription.py`, `update_subscription.py` (`ModuleSubscriptionRepositoryPort.exists_live`) |

### Guardia y modulos efectivos

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-MOD-13 | Un endpoint de modulo responde 403 si la empresa activa no tiene el modulo vigente; el PA actuando pasa | Cerrado | 3.2 n.8, R-ACC-24 | `backend/routers/deps.py:require_module`, `deps.authorize` (`module=`), via `ModuleRepositoryPort.company_has_live_module_sync`; pendiente de implementar (issue de seguimiento): hoy cuenta tambien el modulo del usuario (R-MOD-17) |
| R-MOD-14 | `worker_daily_report` se exige en el backend en los endpoints del parte diario | Cerrado | P17, R-ACC-78 | `backend/routers/v2/daily_report.py` (`require_company(..., module="worker_daily_report")`) |
| R-MOD-15 | `reports` se exige en el backend en los datos del modulo Informes (empresa y empleado, `/manager/reports`). El informe propio (`/reports`) es gratis: usa los turnos y el resumen propios, sin modulo | Cerrado | P17, #496 | `backend/routers/v2/work_logs_read.py:get_work_log_report` (`deps.authorize(..., module="reports")`) |
| R-MOD-16 | Los modulos efectivos de una sesion son los de la empresa activa del token; si la empresa esta suspendida, no hay ninguno (R-ACC-19) | Cerrado | R-ACC-19, P10 | `backend/routers/v2/modules.py:list_my_modules` (`GET /api/v2/modules/me`), `backend/src/module/application/use_cases/list_company_modules.py`; pendiente de implementar (issue de seguimiento): hoy suma los modulos del usuario y, sin empresa en contexto, el PA recibe todos los activos |
| R-MOD-17 | `push_notifications` (#98) se exige en la difusion del manager (`require_company(..., module="push_notifications")`, el PA pasa) y en los avisos automaticos de turno: sin el modulo vigente no se genera ningun aviso, aunque el PA actue. La migracion `5a8e2c1f9d07` lo da de alta activo y lo suscribe a las empresas existentes; `CreateCompanyUseCase` (alta de empresa) y `seed.py` lo suscriben a las nuevas. Sin precio ni cobro por ahora | Cerrado | #98, R-ACC-24 | `backend/routers/v2/notifications.py`, `backend/src/push/application/use_cases/enqueue_work_log_notifications.py`, `backend/src/module/infrastructure/default_module_subscriber.py`, `backend/migrations/versions/5a8e2c1f9d07_push_notifications_module.py` |

### Retiradas

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-MOD-17 | **Retirada.** Las suscripciones de usuario (`scope = user`, `user_id`) se eliminan definitivamente: tambien en el alta publica B2C los modulos se contratan como suscripcion de la empresa del usuario (R-ACC-06) | Retirada | P10, O16, Repaso 2026-11-25 | pendiente de implementar (issue de seguimiento): `SubscriptionScope.user` y el alta de usuario siguen vivos |
| R-MOD-18 | `AppModule.target_scope` y `AppModule.price_monthly` se eliminan | Retirada | P10, S9 | implementada: la migracion `backend/migrations/versions/b7e1a0d10015_catalog_cleanup_and_company_only_subs.py` retira ambas columnas y `backend/models.py:AppModule` ya no las declara |
| R-MOD-19 | `settings.modules` se elimina: la unica fuente de modulos contratados es `module_subscriptions` | Retirada | P9, S9 | pendiente: ninguna pagina de parte diario lee ya `settings.modules` |

### Planes, limites y cobro

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-MOD-20 | Pista Verde paga Cuadrante compartido (5 EUR/mes) e Informes (15 EUR/mes); Azul y Roja los incluyen | Cerrado | `planes-y-precios.md` | no aplica en codigo |
| R-MOD-21 | Un modulo nuevo no queda incluido en ningun plan automaticamente: su precio por plan se decide al lanzarlo | Cerrado | `planes-y-precios.md` | no aplica en codigo |
| R-MOD-22 | Cada empresa tiene un plan asignado en el portal (en fase 0 lo fija el PA; si es personalizado, el PA escribe sus numeros); Odoo recibe el plan desde el portal para facturar y no es la fuente de verdad del plan | Cerrado | O12, O26, Repaso 2026-11-25, Cobros 2026-11-25 (C6) | fase 0 implementada: asignacion del plan por el PA en `backend/contracts.py:PlatformSettings` (topes de los planes comerciales en `PLAN_PRESETS`, precios en `backend/src/module/domain/plan_pricing.py:PLAN_PRICING`), guardada por `backend/src/company/application/use_cases/update_company.py:UpdateCompanyUseCase`; meses activos/inactivos (#279): `backend/src/module/application/use_cases/set_company_plan_month.py`, `backend/src/module/application/use_cases/list_company_plan_months.py`, ruta `backend/routers/v2/admin/plan_months.py`. El envio del plan a Odoo es fase 1, pendiente |
| R-MOD-23 | El recuento facturable de monitores y responsables de un mes natural es el maximo de miembros activos simultaneamente en ese mes; desactivar a uno antes de activar a otro no incrementa el pico, pero activar primero y desactivar despues si suma ese mes | Cerrado | Cobros 2026-11-25 (C1) | `backend/src/module/infrastructure/company_monthly_usage_repository.py:SqlAlchemyCompanyMonthlyUsageRepository.raise_peak` (tabla `company_monthly_usage`, #280); lo suben `add_member`, `set_member_status`, `set_member_role` y `accept_invitation` |
| R-MOD-24 | Un miembro empieza a contar en el recuento del plan cuando acepta la invitacion (membresia activa), no cuando se envia la invitacion | Cerrado | Cobros 2026-11-25 (C1) | `backend/src/membership/application/use_cases/accept_invitation.py:AcceptInvitationUseCase.execute` (#280); `create_invitation` no toca el pico |
| R-MOD-25 | En planes con adicionales (Pista Verde y Pista Azul), el manager puede superar los monitores o responsables incluidos tras confirmar un aviso con el coste adicional del mes; la confirmacion queda registrada en auditoria (`audit_logs`). La confirmacion se pide al invitar, anadir, reactivar o cambiar el rol; aceptar una invitacion no bloquea (R-MEM-24) | Cerrado | Cobros 2026-11-25 (C2), Decision 2026-12-08 | `backend/src/membership/application/use_cases/plan_limits.py:evaluate_member_addition` (#280); accion `member.over_limit_confirmed` (R-AUD-32) |
| R-MOD-26 | Cuando el coste de los miembros adicionales del mes supera el importe del plan superior, el aviso de superacion lo indica y ofrece subir de plan. Se compara el coste total real: cuota actual mas adicionales (monitores y responsables) frente a cuota del plan inmediatamente superior mas los adicionales que quedarian alli. Pista Roja no ofrece subir: remite a Pista Negra | Cerrado | Cobros 2026-11-25 (C2), Decision 2026-12-08 | `backend/src/module/domain/plan_pricing.py:suggest_plan_upgrade` (#280) |
| R-MOD-27 | Pista Roja tiene un tope duro de 50 monitores activos simultaneos; intentar superarlo bloquea el alta o activacion y remite a Pista Negra (a consultar) | Cerrado | Cobros 2026-11-25 (C2) | `backend/src/membership/application/use_cases/plan_limits.py:evaluate_member_addition` (#280); bloquea tambien al aceptar una invitacion |
| R-MOD-28 | El manager dispone de un panel de consumo del mes en curso con su plan, adicionales, pico alcanzado e importe previsto | Cerrado | Cobros 2026-11-25 (C2) | implementada (#281): `backend/src/module/application/use_cases/get_company_usage_panel.py:GetCompanyUsagePanelUseCase.execute` (calculo en `usage_common.py`), ruta `backend/routers/v2/usage.py` (`GET /api/v2/companies/{company_id}/usage`); informe del PA en `backend/src/module/application/use_cases/get_usage_report.py` y `backend/routers/v2/admin/usage_report.py` (`GET /api/v2/admin/usage-report`) |
| R-MOD-29 | El manager puede activar o desactivar el mes natural siguiente desde el portal hasta el dia 25 del mes anterior; despues aplica la configuracion que estuviera guardada | Cerrado | Cobros 2026-11-25 (C8) | parcialmente implementada: el mes activo o inactivo lo marca solo el PA (#279), `backend/src/module/application/use_cases/set_company_plan_month.py:SetCompanyPlanMonthUseCase` y `backend/routers/v2/admin/plan_months.py`; pendiente de implementar (fase 3): edicion por el manager y corte del dia 25 |
| R-MOD-30 | Ante un impago o devolucion notificado por Odoo, se avisa al manager al momento; a los 5 dias la empresa pasa a solo lectura y a los 15 dias queda suspendida conservando sus datos | Cerrado | Cobros 2026-11-25 (C5) | pendiente de implementar (fase 2) |
| R-MOD-31 | El PA puede reactivar manualmente una empresa en solo lectura o suspendida por impago en cualquier momento (por ejemplo, con justificante de pago) | Cerrado | Cobros 2026-11-25 (C5) | pendiente de implementar (fase 2) |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Manager o worker crea una suscripcion o un modulo | 403 | R-MOD-02, R-MOD-08 |
| PA crea un modulo con `code_name` repetido | Error, no se crea | R-MOD-01 |
| PA crea una suscripcion `active` si la empresa ya tiene el modulo vigente | 409 | R-MOD-12 |
| La suscripcion `active` esta vencida (`expires_at` pasado) | No es vigente: 403 en la guardia; se puede crear otra | R-MOD-11, R-MOD-12 |
| Worker sin el modulo llama a un endpoint del parte diario | 403 | R-MOD-13, R-MOD-14 |
| PA actuando sobre una empresa sin el modulo | Pasa la guardia | R-MOD-13 |
| Empresa suspendida con el modulo vigente | Sin modulos efectivos; 403 en la guardia | R-MOD-16 |
| Empresa sin `reports` pide datos de Informes | 403 | R-MOD-15 |
| Modulo desactivado (`is_active = false`) con suscripcion vigente | No cuenta como contratado | R-MOD-05 |
| Se envia una invitacion a un monitor pero aun no la acepta | No suma en el pico mensual del plan | R-MOD-24 |
| Se desactiva un monitor y despues se activa otro en el mismo mes | El pico simultaneo no aumenta | R-MOD-23 |
| Manager en Pista Verde o Azul supera los incluidos | Aviso con el coste adicional (y oferta de subida si sale mas caro); al confirmar, se audita y se permite | R-MOD-25, R-MOD-26 |
| Empresa en Pista Roja intenta activar el monitor 51 simultaneo | Bloqueo; remite a Pista Negra | R-MOD-27 |
| Manager intenta cambiar el estado del mes siguiente el dia 26 | No cambia el mes siguiente; vale lo guardado hasta el dia 25 | R-MOD-29 |
| Impago sin regularizar a los 5 y a los 15 dias | Aviso inmediato, solo lectura a los 5 dias, suspension con datos conservados a los 15 dias; el PA puede reactivar en cualquier momento | R-MOD-30, R-MOD-31 |

## Relacion con otras entidades

- Empresa (`R-EMP`): la suscripcion es de empresa; suspender la empresa invalida sus modulos (R-ACC-19).
- Acceso (`R-ACC`): R-ACC-24 define la guardia; R-ACC-78 la visibilidad del worker en el parte diario.
- Turno (`R-TUR`): el parte diario es el modulo `worker_daily_report`.
- Tarifa (`R-TAR`): la pagina de facturacion y costes es billing basico, no un modulo.
