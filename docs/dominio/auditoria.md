# Auditoria

Prefijo: `R-AUD`. Tabla: `audit_logs`. Modelo: `AuditLog` (`backend/models.py`).
Helper: `backend/audit.py` (`AuditAction`, `record_audit`, `REASON_MAX_LENGTH`).
Puerto de dominio: `backend/src/audit/domain/ports/audit_port.py`.

La [auditoria](../glosario.md) es el registro de quien hizo que, cuando y sobre
quien o que. Solo la consulta el administrador de plataforma (PA). Este fichero
sustituye a la seccion 10 de `logica-negocio-empresa.md` (eliminado, ver historial de git). Las reglas de suplantacion y de concesion del rol de PA viven en
`acceso.md` y aqui se enlazan: R-ACC-65, R-ACC-66 y R-ACC-67.

## Campos

| Campo | Tipo | Obligatorio | Descripcion y restricciones |
|---|---|---|---|
| `id` | UUID | Si | Identificador |
| `action` | texto | Si | Nombre de la accion (R-AUD-10 a R-AUD-25, R-AUD-28 a R-AUD-43) |
| `actor_user_id` | UUID | No | Quien ejecuta la accion: PA, manager o worker (R-AUD-03) |
| `company_id` | UUID | No | Empresa afectada; vacio si la accion no es de una empresa |
| `target_user_id` | UUID | No | Usuario sobre el que recae la accion |
| `target_email` | texto | No | Derivado al consultar a partir de `target_user_id` (no se almacena en `audit_logs`); vacio si no hay objetivo o el usuario ya no existe |
| `old_value` | JSONB | No | Valor anterior |
| `new_value` | JSONB | No | Valor nuevo |
| `reason` | texto | No | Motivo, maximo 500 caracteres (R-AUD-02) |
| `extra_data` | JSONB | No | Datos adicionales de la accion; `{}` si no hay |
| `created_at` | fecha y hora | Si | Instante del evento, naive en UTC |
| `admin_user_id` | UUID | No | **Retirada (R-AUD-04).** Se elimina conservando su informacion en los eventos viejos |
| `impersonated_user_id` | UUID | No | **Retirada (R-AUD-04).** Se elimina conservando su informacion en los eventos viejos |

## Reglas

### Evento

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-01 | El evento se anade a la misma transaccion que el cambio auditado: se confirma o se descarta con el. El registro nunca hace commit por su cuenta | Cerrado | 10 | `backend/audit.py:record_audit` |
| R-AUD-02 | `reason` se recorta a 500 caracteres al registrar | Cerrado | 10 | `backend/audit.py:REASON_MAX_LENGTH` |
| R-AUD-03 | `actor_user_id` es quien ejecuta la accion, no siempre el PA: el manager que anade o desactiva un worker (P6) o edita tipos de turno e impuestos (S1), y el worker de una empresa autonoma que edita sus tarifas (P7, S7) | Cerrado | P6, P7, S1, S7 | `backend/audit.py:record_audit` ya recibe el actor; pendiente de implementar (issue de seguimiento): hoy esas escrituras solo las hace el PA |
| R-AUD-04 | Las columnas heredadas `admin_user_id` e `impersonated_user_id` se eliminan tras conservar su informacion en los eventos viejos; `record_audit` deja de escribir `admin_user_id` | Cerrado | 10, Repaso 2026-11-25 (ronda 2 7.2) | pendiente de implementar (issue de seguimiento): siguen en `backend/models.py:AuditLog` y `backend/audit.py:record_audit` |
| R-AUD-05 | Cada accion usa un nombre de `AuditAction`; el listado de nombres conocidos incluye tambien las acciones heredadas (R-AUD-22, R-AUD-26) | Cerrado | 10 | `backend/audit.py:AuditAction`, `backend/src/audit/infrastructure/audit_query_repository.py:LEGACY_ACTIONS`, `backend/src/audit/infrastructure/audit_query_repository.py:SqlAlchemyAuditQuery.known_actions` |

### Consulta

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-06 | Solo el PA consulta la auditoria; manager y worker reciben 403 | Cerrado | `revision-base.md` (matriz de permisos) | `backend/routers/v2/admin/audit_logs.py` (`require_platform_admin` en el router) |
| R-AUD-07 | La consulta admite filtros por empresa, actor, usuario objetivo, accion y rango de fechas (`from`, `to`) | Cerrado | 10 | `backend/src/audit/application/use_cases/list_audit_logs.py:ListAuditLogsUseCase`, `backend/src/audit/infrastructure/audit_query_repository.py:SqlAlchemyAuditQuery.list_logs` |
| R-AUD-08 | La consulta se pagina (`limit` 1 a 200, por defecto 50, y `offset`) y ordena por fecha descendente | Cerrado | 10 | `backend/src/audit/application/use_cases/list_audit_logs.py:ListAuditLogsUseCase`, `backend/src/audit/infrastructure/audit_query_repository.py:SqlAlchemyAuditQuery.list_logs` |
| R-AUD-09 | Si `from` es posterior a `to`, la consulta responde 422 | Cerrado | 10 | `backend/src/audit/application/use_cases/list_audit_logs.py:ListAuditLogsUseCase` |

### Acciones vigentes

Contrastadas con `grep -n '= "' backend/audit.py` (36 acciones) y con
`LEGACY_ACTIONS` de `backend/src/audit/infrastructure/audit_query_repository.py`.

| ID | Regla: accion y cuando se registra | Estado | Codigo |
|---|---|---|---|
| R-AUD-10 | `company.created`: alta de empresa por el PA o de un trabajo propio por el usuario (R-EMP-06), este con `source = self_service_company` y junto a `member.added` en la misma transaccion | Cerrado | `create_company`, `create_own_company` |
| R-AUD-11 | `company.updated`: cambio de `name`, por el PA o por el worker unico de una autonoma (R-EMP-07) | Cerrado | `common.py:COMPANY_EVENT_ACTIONS` |
| R-AUD-12 | `company.suspended` y `company.reactivated`: cambio de `is_active`, con el actor | Cerrado | `common.py:company_event` |
| R-AUD-13 | `company.managed_changed`: cambio de `is_managed` (S7), solo PA | Cerrado | `common.py:COMPANY_EVENT_ACTIONS` |
| R-AUD-14 | `company.deleted`: borrado de empresa | Cerrado | `delete_company` |
| R-AUD-15 | `company.tax_config_changed` y `company.worklog_definitions_changed`: edicion de impuestos o tipos de turno, por el PA o por el manager (S1) | Cerrado | `common.py:COMPANY_EVENT_ACTIONS`; la edicion por el manager: pendiente de implementar (issue de seguimiento) |
| R-AUD-16 | `company.settings_changed`: cambio de ajustes de empresa (`settings`, editables por manager y PA) o de plataforma (solo PA) (R-EMP-07, R-EMP-08, R-EMP-45 a R-EMP-49). El codigo registra los ajustes de plataforma con otro nombre (R-AUD-37, pregunta O31) | Cerrado | `common.py:COMPANY_EVENT_ACTIONS` |
| R-AUD-17 | `member.added` y `member.reactivated`: alta, invitacion/aceptacion (R-MEM-24) y reactivacion de membresia; el manager tambien gestiona workers (P6) | Cerrado | `add_member`; invitaciones y ejecucion por el manager: pendiente de implementar (issue de seguimiento) |
| R-AUD-18 | `member.deactivated` y `member.removed`: desactivacion y borrado de membresia (con turnos se desactiva, sin turnos se borra); el manager tambien desactiva workers (P6) | Cerrado | `set_member_status`, `remove_member`; la ejecucion por el manager: pendiente de implementar (issue de seguimiento) |
| R-AUD-19 | `member.role_changed`: cambio de rol de una membresia, solo PA | Cerrado | `set_member_role` |
| R-AUD-20 | `member.rates_changed`: cambio de tarifa, bruto/neto o impuestos propios, con valor anterior y nuevo; tambien el worker en empresa autonoma (P7) | Cerrado | `set_member_rates`; el worker: pendiente de implementar (issue de seguimiento) |
| R-AUD-21 | `user.status_changed`: activacion o desactivacion de un usuario (ronda 2 7.3) | Cerrado | `backend/src/access/application/use_cases/user/common.py:audit_status_change`, que llaman `SetUserStatusUseCase` y `UpdateUserUseCase`; se lista con `AuditQueryPort.known_actions` (`backend/src/audit/infrastructure/audit_query_repository.py:SqlAlchemyAuditQuery`, que une `AuditAction` y `LEGACY_ACTIONS`) |
| R-AUD-22 | `2fa_reset`: el PA resetea el 2FA de un usuario; pasa al formato comun (`record_audit`) con `actor_user_id` y `target_user_id`, sin usar `impersonated_user_id` (ronda 2 7.2) | Cerrado | `backend/src/access/application/use_cases/user/reset_user_two_factor.py:ResetUserTwoFactorUseCase` |

Las rutas sin carpeta de la columna "Codigo" son casos de uso de
`backend/src/company/application/use_cases/` (R-AUD-10 a R-AUD-16) y de
`backend/src/membership/application/use_cases/` (R-AUD-17 a R-AUD-20). Todas las filas tienen el origen
en la seccion 10 de `logica-negocio-empresa.md` (eliminado, ver historial de git), salvo lo que cita una decision
(P6, P7, S1, S7, Repaso 2026-11-25).

### Acciones nuevas por las decisiones de revision

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-23 | `impersonation.started`: el inicio de cada suplantacion se registra con el PA como actor y el usuario suplantado como objetivo (R-ACC-67) | Cerrado | P4, O22, Repaso 2026-11-25 | `backend/src/access/application/use_cases/auth/impersonate_user.py:ImpersonateUserUseCase` |
| R-AUD-24 | `impersonation.ended`: el fin de cada suplantacion se registra con el PA como actor y el usuario suplantado como objetivo (R-ACC-67) | Cerrado | P4, O22, Repaso 2026-11-25 | `backend/src/access/application/use_cases/auth/stop_impersonation.py:StopImpersonationUseCase` |
| R-AUD-25 | `user.platform_admin_granted`: la concesion del rol de PA, por seed o comando de servidor, se registra en `audit_logs` (R-ACC-65) | Cerrado | P5, O22, Repaso 2026-11-25 | `backend/seed.py:seed_initial_data`, `backend/dev_seed.py:ensure_dev_admin_user`, `backend/scripts/grant_platform_admin.py:grant_platform_admin` |
| R-AUD-29 | `user.registered`: el alta publica registra usuario y empresa autonoma creada sin guardar contrasena ni token (R-ACC-75, R-ACC-84) | Cerrado | #200 | `backend/src/access/application/use_cases/auth/register_user.py:RegisterUserUseCase` |
| R-AUD-30 | `user.email_verified`: la confirmacion de correo registra el instante de verificacion sin guardar el token (R-ACC-85) | Cerrado | #200 | `backend/src/access/application/use_cases/auth/verify_email.py:VerifyEmailUseCase` |
| R-AUD-31 | `company.plan_months_changed`: cambio de un mes del plan de una empresa (activo o inactivo), solo PA, con `old_value` y `new_value` `{month, is_active}` (R-MOD-22); repetir el valor que ya hay no audita | Cerrado | #279 | `backend/src/module/application/use_cases/set_company_plan_month.py:SetCompanyPlanMonthUseCase` |
| R-AUD-32 | `member.over_limit_confirmed`: el manager o el PA confirman superar los monitores o responsables incluidos en Pista Verde o Pista Azul al invitar, anadir, reactivar o cambiar el rol; `new_value` guarda plan, rol, incluidos, recuento previsto, coste adicional del mes, pico previsto y la sugerencia de subida si la hubo (R-MOD-25, R-MOD-26). Va en la misma transaccion que el cambio (R-AUD-01) | Cerrado | #280 | `backend/src/membership/application/use_cases/plan_limits.py:evaluate_member_addition` y los casos de uso que la llaman |
| R-AUD-33 | `calendar_feed.token_created`: el usuario crea o regenera el token del feed de calendario de su membresia (R-ACC-99); `company_id` es la empresa de la membresia, actor y usuario afectado son el propio usuario y `new_value` guarda solo `regenerated`. Nunca se registra el token ni su hash. Va en la misma transaccion que el cambio (R-AUD-01) | Cerrado | #128 | `backend/src/membership/application/use_cases/create_calendar_feed_token.py:CreateCalendarFeedTokenUseCase` |
| R-AUD-34 | `calendar_feed.token_revoked`: el usuario revoca el token del feed de su membresia, sin `new_value` ni token. Va en la misma transaccion que el borrado (R-AUD-01). Las consultas del feed no se auditan | Cerrado | #128 | `backend/src/membership/application/use_cases/revoke_calendar_feed_token.py:RevokeCalendarFeedTokenUseCase` |
| R-AUD-35 | `notification.broadcast`: cada difusion del manager o del PA (#98) registra la empresa como `company_id`, el actor como `actor_user_id` y en `new_value` `{recipient_count, recipients}` (`all` o `seleccion`). Nunca se guarda el titulo ni el cuerpo del aviso. Va en la misma transaccion que los avisos creados (R-AUD-01); una difusion rechazada (422 o 429) no audita | Cerrado | #98 | `backend/src/push/application/use_cases/broadcast_notification.py:BroadcastNotificationUseCase` |
| R-AUD-36 | `work_log.amount_recalculated`: recalculo de un turno que quedo sin sumar un plus sin importe (R-TAR-31). Un evento por turno cambiado, con el miembro como usuario afectado; `old_value` y `new_value` guardan `gross_amount`, `net_amount` y `missing_extras`, y `extra_data` guarda `work_log_id` y los pluses incorporados. Va en la misma transaccion que el cambio (R-AUD-01); la vista previa no audita | Cerrado | #564 | `backend/src/work_log/application/use_cases/recalculate_missing_extras.py:RecalculateMissingExtrasUseCase` |

### Acciones sin decision previa

Reglas que describen el codigo vigente.

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-37 | `company.platform_settings_changed`: cambio de los ajustes de plataforma de una empresa, solo PA, con `old_value` y `new_value` `{platform_settings}`; guardar sin cambios no audita (R-EMP-16). Ver R-AUD-16 y la pregunta O31 | Cerrado | codigo vigente | `backend/src/company/application/use_cases/common.py:COMPANY_EVENT_ACTIONS`, `backend/src/company/application/use_cases/update_company.py:UpdateCompanyUseCase` |
| R-AUD-38 | `member.invited`: creacion, renovacion o reenvio de una invitacion por el manager o el PA (R-MEM-23 a R-MEM-25); `new_value` guarda `invitation_id`, `email` y `expires_at`, nunca el token. El reenvio lleva ademas `old_value` y `reason = resend`. Si falla el envio del correo no queda evento (R-AUD-01) | Cerrado | codigo vigente | `backend/src/membership/application/use_cases/create_invitation.py:CreateInvitationUseCase`, `backend/src/membership/application/use_cases/resend_invitation.py:ResendInvitationUseCase` |
| R-AUD-39 | `member.invitation_cancelled`: cancelacion de una invitacion no aceptada, con `invitation_id`, `email` y estado anterior y nuevo; cancelar una ya cancelada no audita | Cerrado | codigo vigente | `backend/src/membership/application/use_cases/cancel_invitation.py:CancelInvitationUseCase` |
| R-AUD-40 | `notification_settings.updated`: guardado de los ajustes de avisos de turno de una empresa por el manager o el PA, con modo, envio alternativo por correo y plantillas anteriores y nuevos; cada guardado audita, tambien sin cambios | Cerrado | codigo vigente (#97) | `backend/src/push/application/use_cases/save_notification_settings.py:SaveNotificationSettingsUseCase` |
| R-AUD-41 | `support_report.status_changed`: cambio de estado de un reporte de soporte por el PA; `company_id` y `target_user_id` son los del reporte, `old_value` y `new_value` guardan `status` y `extra_data` guarda `support_report_id`. Repetir el estado actual no audita | Cerrado | codigo vigente (#359) | `backend/src/support/application/use_cases/update_support_report_status.py:UpdateSupportReportStatusUseCase` |
| R-AUD-42 | `user.sessions_viewed`: cada consulta del PA a las sesiones de un usuario (R-ACC-126), con el PA como actor y el usuario como objetivo; `extra_data` guarda solo `session_count`, nunca la IP ni el dispositivo. Si no se puede registrar el evento, la consulta no devuelve datos | Cerrado | #745 | `backend/src/access/application/use_cases/auth/admin_list_user_sessions.py:AdminListUserSessionsUseCase` |
| R-AUD-43 | `user.sessions_revoked`: el PA cierra una sesion o todas las activas de un usuario (R-ACC-126), con el usuario como objetivo; `extra_data` guarda `session_ids` con las sesiones activas que la peticion manda cerrar, en un solo evento por peticion (si otra peticion cierra alguna a la vez, puede figurar en los dos eventos). Va en la misma transaccion que la revocacion (R-AUD-01); si no habia nada que cerrar no audita | Cerrado | #745 | `backend/src/access/application/use_cases/auth/admin_revoke_user_sessions.py:AdminRevokeUserSessionsUseCase` |

### Acciones historicas de turnos

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-26 | `create_work_log`, `update_work_log`, `delete_work_log` y `create_work_log_bulk` son acciones solo historicas: los eventos existentes se conservan y se consultan, y dejaron de escribirse cuando P4 paso a suplantacion y "ver como" de solo lectura, en los que el PA no escribe turnos (R-ACC-47, R-ACC-53, R-ACC-66) | Retirada | P4, Repaso 2026-11-25 (ronda 2 7.1) | `backend/src/audit/infrastructure/audit_query_repository.py:LEGACY_ACTIONS`; la escritura de turnos v2 (`backend/routers/v2/work_logs.py`) no escribe auditoria |
| R-AUD-27 | No se auditan los turnos en general (creacion, edicion ni borrado); basta el `calculation_snapshot` guardado en cada turno. Excepcion: el recalculo de pluses sin importe (R-AUD-36) | Cerrado | O21, Repaso 2026-11-25 | no aplica |

### Retencion

| ID | Regla | Estado | Origen | Codigo |
|---|---|---|---|---|
| R-AUD-28 | La auditoria se conserva siempre, sin purga automatica. El PA puede purgar a mano eligiendo una fecha: ve cuantos registros hay anteriores y confirma en un dialogo; la purga se audita como `audit.purged` (quien, hasta que fecha y cuantos) y ese apunte no se borra | Cerrado | O20, Repaso 2026-11-25 (ronda 2 7.4) | `backend/src/audit/application/use_cases/preview_audit_purge.py`, `backend/src/audit/application/use_cases/purge_audit_logs.py:PurgeAuditLogsUseCase` |

## Casos limite

| Caso | Resultado esperado | Regla |
|---|---|---|
| Falla el cambio auditado | No queda evento: la transaccion se descarta | R-AUD-01 |
| `reason` de 600 caracteres | Se guarda recortado a 500 | R-AUD-02 |
| Manager o worker pide `GET /v2/admin/audit-logs` | 403 | R-AUD-06 |
| `from` posterior a `to` | 422 | R-AUD-09 |
| `limit` 500 | 422 (maximo 200) | R-AUD-08 |
| Evento de la accion `create_work_log` anterior a P4 | Se consulta como cualquier otro | R-AUD-26 |
| PA suplantando a un worker | No hay escrituras que auditar; solo inicio y fin | R-AUD-23, R-AUD-24 |
| Evento sin empresa (`2fa_reset`, concesion de PA) | `company_id` vacio; el filtro por empresa no lo devuelve | R-AUD-07 |

## Relacion con otras entidades

- Acceso (`acceso.md`): R-ACC-53 (retirada), R-ACC-65, R-ACC-66 y R-ACC-67
  definen que se audita de la suplantacion y de la concesion del rol de PA.
- Empresa (`empresa.md`): `settings` solo guarda `default_is_gross` (R-EMP-45 a
  R-EMP-49); `company.settings_changed` se mantiene con ese alcance. Empresa
  gestionada o autonoma es `is_managed` (R-AUD-13).
- Membresia (`membresia.md`): altas, invitaciones, bajas y cambios de rol y tarifa
  de R-AUD-17 a R-AUD-20.
