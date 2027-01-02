# Auditoria del acceso del administrador de plataforma y encaje legal (RGPD, LSSI)

> **Documento base para revision y validacion por un abogado o delegado de proteccion de datos (DPO). No constituye asesoramiento juridico definitivo.**

- **Fecha del analisis**: 2026-12-11
- **Issue de referencia**: `#406`
- **Decisiones confirmadas por el responsable (2026-12-11)**:
  - **Titular y roles**: los que figuran en `frontend/src/lib/legal-config.ts` (`Vesotel Soporte y Telecomunicaciones, S.L.`, NIF `B21887302`, domicilio `Calle López de Hoyos 38, 28006 Madrid`, `Registro Mercantil de Madrid, hoja 868814`, contacto `hola@vesotel.com` / `NEXT_PUBLIC_CONTACT_EMAIL`, servicio `Vesotel Jornadas`).
  - **Asesor legal / DPO**: no hay ninguno contratado actualmente; se buscara despues. Cada punto que requiere criterio juridico queda marcado para validacion.
  - **Acceso a produccion (servidor, base de datos y copias de seguridad)**: exclusivo del responsable.
- **Actualizacion (2027-01-02, `#490`)**: el modo `view_as` esta retirado de backend y frontend. Las menciones a `view_as` de este documento describen el estado en la fecha del analisis.

---

## 1. Resumen ejecutivo de hallazgos

| Severidad | Hallazgo | Impacto RGPD / LSSI | Accion recomendada |
|---|---|---|---|
| Critico | Copia sin anonimizar de produccion a local (`scripts/sync_db.sh` y `scripts/sync_to_prod.sh`) | Expone toda la BD de produccion en claro en el equipo local del responsable; `sync_to_prod.sh` guarda ademas `backup_prod_*.sql` en el directorio de trabajo (arts. 5.1.c, 5.1.f y 32 RGPD) | Retirar `sync_to_prod.sh` y eliminar o sustituir `sync_db.sh` por volcado anonimizado / `docs/operaciones/datos-de-prueba.md` |
| Critico | Asistente IA con Anthropic (`ClaudeCliAssistant`) sin DPA comercial ni mencion en textos legales | Envia preguntas e historial de usuarios a Anthropic (EE. UU.) usando token de suscripcion (`CLAUDE_CODE_OAUTH_TOKEN`) en lugar de API comercial con DPA/SCC, y no figura en `/privacidad` ni en `contrato-encargado-tratamiento.md` | Anadir aviso en la interfaz del chat, regularizar mediante API comercial con DPA/SCC o desactivar en produccion hasta validar transferencia internacional |
| Alto | Bypass directo del PA sobre datos laborales y economicos de escuelas (`backend/access_policy.py:authorize_company`) | Permite leer y escribir turnos, importes, descripciones, tarifas y difusiones push en cualquier escuela fuera de suplantacion, sin auditoria en lecturas ni en escritura de turnos (`GET /api/v2/work-logs` con fechas sin `company_id` devuelve turnos de toda la plataforma) | Eliminar bypass operativo del PA (`R-ACC-101`, `R-ACC-102`); a corto plazo exigir `company_id` obligatorio en `GET /api/v2/work-logs` |
| Alto | Modo `view_as` heredado activo sin auditoria | Retirado en `ADR-0012` (`R-ACC-44` a `R-ACC-49`), sigue operativo en `SwitchScopeUseCase` y `access_policy.py` sin dejar apunte en `audit_logs` | Completar `ADR-0012` retirando `view_as` de backend y frontend |
| Alto | Sin borrado/anonimizacion de usuarios ni baja efectiva de empresas con datos | `DeleteCompanyUseCase` bloquea cualquier empresa con miembros, turnos o suscripciones; no existe endpoint ni procedimiento de supresion ni portabilidad (arts. 17, 20 y 28.3.g RGPD) | Disenar e implementar exportacion, anonimizacion/borrado de usuarios y baja de empresas con sus datos |
| Alto | Desajuste de rol RGPD entre B2B (escuelas) y B2C (alta publica gratuita) | `/privacidad` y `/terminos` solo describen el modelo de escuela cliente (Responsable + Encargado art. 28) y no cubren el alta publica individual (`POST /api/v2/auth/register` y Google OAuth), donde Vesotel S.L. actua como Responsable | Actualizar `/privacidad` y `/terminos` diferenciando B2B y B2C; validar con abogado el tratamiento de texto libre |
| Medio | Huecos de auditoria y gobierno de `audit_logs` | Altas sin empresa, cambios de email/nombre/rol en `UpdateUserUseCase`, `reset-password-email` y suscripciones de modulos no se auditan; la suplantacion no exige `reason`; `audit_logs` crece sin retencion y solo el PA puede purgarlo | Completar eventos de auditoria, exigir `reason` en suplantacion (`R-ACC-103`), fijar retencion, bloquear purga reciente y valorar consulta para la escuela |
| Medio | Desactualizacion de textos legales, cookies/`localStorage` y proveedores | Faltan Google OAuth, Web Push, reportes de soporte, feed iCal, 5 tipos de correos SMTP, 4 cookies tecnicas y 5 claves de `localStorage` (mientras `/cookies` lista 2 inexistentes o residuales); el checkbox de terminos en `/register` no se persiste en BD y Google OAuth lo omite | Actualizar `/privacidad`, `/cookies`, `/terminos` y `contrato-encargado-tratamiento.md`; persistir aceptacion de terminos en BD |
| Medio | Seguridad operativa y copias de seguridad | 2FA opcional incluso para PA; backups en NAS sin cifrado a nivel de fichero; `pre-migrate/` y `clases-vesotel-antiguo` sin retencion ni purga; restauracion en produccion sin ensayar; falta procedimiento escrito de brechas (48 h / 72 h) | Exigir 2FA al PA, cifrar backups en NAS, fijar retencion de backups antiguos, ensayar restauracion y documentar procedimiento de brechas |

---

## 2. Inventario de acceso del administrador de plataforma (PA)

### 2.1. API de administracion (`/api/v2/admin/...`)

| Acceso / Endpoint | Ruta de codigo comprobada | Datos personales expuestos o modificables | Auditoria actual (`audit_logs`) | Valoracion | Recomendacion de aviso |
|---|---|---|---|---|---|
| `GET /api/v2/admin/users` y `GET /api/v2/admin/users/{user_id}` | `backend/routers/v2/admin/users.py`, `backend/routers/v2/user_schemas.py` (`UserOut`) | `id`, `email`, `first_name`, `last_name`, `role`, `is_active`, `must_change_password`, `is_2fa_enabled`, `created_at` (no expone hash de contrasena, `otp_secret` ni `google_sub`) | Ninguna | Necesario | Privacidad y contrato de encargado |
| `POST /api/v2/admin/users` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/user/create_user.py` (`CreateUserUseCase`) | Crea usuario verificado (`email`, `first_name`, `last_name`) y opcionalmente membresia | Solo `member.added` si incluye `company_id`; sin empresa no audita | Necesario (anadir auditoria `user.created`) | Correo de bienvenida, privacidad y terminos |
| `PUT /api/v2/admin/users/{user_id}` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/user/update_user.py` (`UpdateUserUseCase`) | Modifica `email`, `first_name`, `last_name`, `is_active` o degrada a `user` (no promueve a `admin`, `R-ACC-65`) | Solo `user.status_changed` si cambia `is_active`; cambios de email/nombre/rol no se auditan | Necesario (auditar todos los cambios) | Privacidad y contrato de encargado |
| `PUT /api/v2/admin/users/{user_id}/status` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/user/set_user_status.py` (`SetUserStatusUseCase`) | Activa o suspende la cuenta en toda la plataforma (`is_active`) | `user.status_changed` | Necesario | Terminos (ya cubierto) y aviso a escuela o usuario |
| `POST /api/v2/admin/users/{user_id}/reset-password-email` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/user/reset_user_password.py` (`ResetUserPasswordUseCase`) | Marca `must_change_password = true` y envia enlace de restablecimiento por correo | Ninguna | Necesario (anadir auditoria) | El propio correo de restablecimiento informa al usuario |
| `POST /api/v2/admin/users/{user_id}/reset-2fa` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/user/reset_user_two_factor.py` (`ResetUserTwoFactorUseCase`) | Desactiva 2FA, borra `otp_secret` y revoca sesiones activas del usuario | `2fa_reset` | Necesario | Contrato de encargado; valorar correo informativo al usuario |
| `GET /api/v2/admin/users/{user_id}/sessions`, `DELETE /api/v2/admin/users/{user_id}/sessions` y `DELETE /api/v2/admin/users/{user_id}/sessions/{session_id}` | `backend/routers/v2/admin/users.py`, `backend/src/access/application/use_cases/auth/admin_list_user_sessions.py`, `admin_revoke_user_sessions.py` | Sesiones del usuario: dispositivo, IP, creacion y ultima actividad (sin huellas de token); cierra una o todas las activas (`R-ACC-126`) | `user.sessions_viewed` en cada consulta y `user.sessions_revoked` en cada cierre, sin IP ni dispositivo | Necesario (seguridad de la cuenta) | Privacidad y contrato de encargado |
| `GET /api/v2/admin/users/{user_id}/companies` | `backend/routers/v2/admin/users.py`, `backend/routers/v2/companies.py` (`read_user_companies`) | Empresas del usuario (activas e inactivas), rol, `is_gross` y `rates_config` (tarifas e impuestos propios) | Ninguna | Restringir (omitir `rates_config` en este listado; retirar duplicado fuera de `/admin/`) | Privacidad y contrato de encargado |
| `POST /api/v2/admin/impersonate/{user_id}` y `POST /api/v2/auth/stop-impersonation` | `backend/routers/v2/admin/users.py`, `backend/routers/v2/auth.py`, `impersonate_user.py`, `impersonation_end.py`, `backend/access_policy.py` (`assert_impersonation_read_only`), `frontend/src/components/view-as-banner.tsx` | Suplantacion de solo lectura (10 min, `R-ACC-66` a `R-ACC-68`, `ADR-0012`; prohibida sobre si mismo y otros PA, `R-ACC-87`). Da lectura a todo lo que ve el suplantado: turnos, importes, descripciones, tarifas, calendario, `GET /api/v2/auth/sessions` (IPs y dispositivos), `GET /api/v2/push/subscriptions` y `GET /api/v2/companies/{id}/push-preferences/me` | `impersonation.started` e `impersonation.ended` (solo si cierra manualmente; si expira a los 10 min no hay evento de fin). Sin `reason` | Restringir (exigir `reason` obligatorio, `R-ACC-103`; valorar excluir `/auth/sessions` en suplantacion y consulta para la escuela) | Banner al PA (ya existe); anadir en privacidad, terminos y contrato; valorar aviso o registro visible a escuela/usuario |
| `GET/POST/PUT/DELETE /api/v2/admin/companies...` | `backend/routers/v2/admin/companies.py`, `backend/routers/v2/companies.py` (`schemas.py:CompanyFull`) | Datos de empresa (`name`, `tax_config`, `worklog_definitions`, `settings`, `platform_settings`); con `?include=members` devuelve todos los miembros con `email`, nombre y `rates_config` | Escrituras auditadas (`company.created`, `company.updated`, `company.suspended`, `company.reactivated`, `company.managed_changed`, `company.tax_config_changed`, `company.settings_changed`, `company.platform_settings_changed`, `company.worklog_definitions_changed`, `company.deleted`); lecturas no | Necesario para gestion; Restringir `?include=members` para no exponer `rates_config` por defecto y retirar duplicados de `companies.py` | Privacidad y contrato de encargado |
| `GET/POST/DELETE/PUT /api/v2/admin/companies/{id}/members...` | `backend/routers/v2/admin/members.py`, `backend/routers/v2/member_schemas.py` | Lista miembros con `email`, nombre, rol y `rates_config`; anade, elimina/desactiva, cambia estado y rol (`R-ACC-29`) | Escrituras auditadas (`member.added`, `member.reactivated`, `member.deactivated`, `member.removed`, `member.role_changed`, `member.over_limit_confirmed`); lecturas no | Necesario para soporte/roles; Restringir `rates_config` en lectura general | Contrato de encargado |
| `GET/POST/DELETE /api/v2/admin/companies/{id}/invitations...` | `backend/routers/v2/admin/invitations.py` | Correos invitados, estado de invitacion, creacion, reenvio y cancelacion | `member.invited`, `member.invitation_cancelled` | Necesario | Privacidad y contrato de encargado |
| `GET/POST/PUT /api/v2/admin/modules...` y `/modules/subscriptions...` | `backend/routers/v2/admin/modules.py`, `backend/routers/v2/modules.py` | Catalogo de modulos y suscripciones por empresa (campo `notes` libre) | Ninguna | Necesario (anadir auditoria en cambios de suscripcion; no guardar PII en `notes`) | No requiere aviso especifico |
| `GET/PUT /api/v2/admin/companies/{id}/plan-months...`, `GET /api/v2/admin/usage-report`, `GET /api/v2/companies/{id}/usage` | `backend/routers/v2/admin/plan_months.py`, `usage_report.py`, `usage.py` | Meses activos del plan y picos agregados de monitores y responsables (sin PII individual) | `company.plan_months_changed` en escritura | Necesario | Cubierto por relacion comercial/contrato |
| `GET /api/v2/admin/companies/{id}/notification-stats` | `backend/routers/v2/admin/notification_stats.py` | Contadores agregados de avisos push por empresa (sin texto ni destinatarios) | Ninguna | Necesario | No requiere aviso adicional |
| `GET/PATCH /api/v2/admin/support-reports...` | `backend/routers/v2/admin/support_reports.py`, `backend/routers/v2/support.py`, `backend/email_utils.py` (`send_support_report_email`) | `user_email`, `company_name`, `subject`, `description`, `url`, `technical_detail`, `user_agent`; ademas envia copia por correo a `SUPPORT_EMAIL` | `support_report.status_changed` en PATCH; lecturas no | Necesario (fijar plazo de retencion) | Privacidad y aviso breve en el formulario de soporte |
| `GET/POST /api/v2/admin/audit-logs...` | `backend/routers/v2/admin/audit_logs.py`, `backend/src/audit/infrastructure/audit_query_repository.py`, `purge_audit_logs.py` | Toda la auditoria multiempresa: `actor_email`, `company_id`, `target_user_id`, `old_value`/`new_value` (incluye tarifas en `member.rates_changed`), `reason`, `extra_data` (incluye `target_email` en `impersonation.started` y `2fa_reset`); purga manual (`R-AUD-28`) | `audit.purged` en purga; lecturas no | Restringir (fijar retencion maxima, impedir purga de eventos recientes y valorar consulta por empresa para el Responsable) | Privacidad y contrato (clausula 14) |

### 2.2. Rutas operativas con bypass del PA (`/api/v2/...`), `view_as` y asistente IA

| Acceso / Endpoint | Ruta de codigo comprobada | Datos personales expuestos o modificables | Auditoria actual (`audit_logs`) | Valoracion | Recomendacion de aviso |
|---|---|---|---|---|---|
| `GET /api/v2/work-logs` | `backend/routers/v2/work_logs_read.py`, `backend/routers/v2/work_log_scope.py` (`resolve_work_log_scope`) | Turnos completos (`gross_amount`, `net_amount`, `description`, `extra_data`, `calculation_snapshot`). Si el PA envia `start_date` o `end_date` sin `company_id`, devuelve turnos de todas las empresas (`work_log_scope.py:36-44`) | Ninguna | Eliminar acceso directo del PA (`R-ACC-102`); mientras tanto exigir `company_id` obligatorio | Privacidad y contrato (solo acceso mediante suplantacion auditada) |
| `GET /api/v2/work-logs/summary`, `GET /api/v2/work-logs/reports`, `GET /api/v2/work-logs/billing-summary`, `GET /api/v2/companies/{id}/dashboard-summary`, `GET /api/v2/companies/{id}/daily-report` | `backend/routers/v2/work_logs_read.py`, `dashboard.py`, `daily_report.py`, `frontend/src/app/(app)/admin/daily-reports/` | Lectura directa de importes brutos/netos, correos, nombres y descripciones de turnos, saltandose `require_module` (`R-ACC-24`) | Ninguna | Eliminar acceso directo del PA (`R-ACC-102`); usar solo suplantacion auditada (`ADR-0012`) | Privacidad y contrato |
| `POST /api/v2/work-logs`, `POST /api/v2/work-logs/bulk`, `POST /api/v2/work-logs/{id}/recalculate-preview`, `PUT /api/v2/work-logs/{id}`, `DELETE /api/v2/work-logs/{id}` | `backend/routers/v2/work_logs.py`, `backend/access_policy.py` (`can_write_work_log`) | El PA puede crear, editar, recalcular y borrar turnos en cualquier escuela y disparar avisos push/email a monitores | Ninguna (`R-AUD-27`) | Eliminar (`R-ACC-101`): incompatible con minimizacion e instrucciones del responsable (arts. 5.1.c y 28.3.a RGPD) | Prohibirlo en politica y contrato salvo instruccion documentada |
| `GET /api/v2/companies/{id}/rates`, `PUT .../members/{uid}/rates`, `PUT .../members/{uid}/settings`, `PUT .../members/order`, `GET/PUT /api/v2/companies/{id}/settings` | `backend/routers/v2/members.py`, `companies.py`, `backend/access_policy.py` | Lectura y modificacion directa de tarifas, modo bruto/neto, impuestos y ajustes operativos de empresa o miembro | `member.rates_changed` y `company.*`; `order` y `member.settings` no se auditan | Eliminar / Restringir bypass en rutas operativas (`R-ACC-101`, `R-ACC-102`) | Contrato de encargado |
| `GET/PUT /api/v2/companies/{id}/notification-settings` y `POST /api/v2/companies/{id}/notifications/broadcast` | `backend/routers/v2/notification_settings.py`, `notifications.py` | Edita plantillas de avisos y envia difusiones push masivas a monitores de cualquier escuela | `notification_settings.updated`, `notification.broadcast` (sin guardar texto) | Eliminar permiso de `broadcast` para PA (`R-ACC-101`); Restringir ajustes a soporte si procede | Contrato de encargado |
| `POST /api/v2/auth/switch-scope` con `view_as` o `company_id` para PA | `backend/src/access/application/use_cases/auth/switch_scope.py`, `backend/access_policy.py` | Permite al PA adoptar vista de `manager` o `worker` o fijar `cid` pese a estar retirado en `ADR-0012` y `R-ACC-40` | Ninguna | Eliminar (completar `ADR-0012` y `R-ACC-40`) | Deja de existir al retirarse |
| `GET /api/v2/users/{user_id}` | `backend/routers/v2/users.py`, `backend/routers/deps.py` (`manages_user`) | Bypass del PA fuera de `/admin/` para leer ficha de cualquier usuario | Ninguna | Eliminar bypass; usar `/api/v2/admin/users/{id}` (`R-ACC-25`) | Privacidad y contrato |
| `POST /api/v2/assistant/ask` | `backend/routers/v2/assistant.py`, `backend/src/assistant/infrastructure/claude_cli_assistant.py` | No consulta BD ni datos de empresa; envia rol, pregunta, historial y docs `.md` estaticos de `/app/knowledge`. El PA no ve chats de otros usuarios | Ninguna (no persiste historial ni contenido en logs) | Necesario (sin acceso del PA a PII ajena); Restringir/regular proveedor externo Anthropic (seccion 9) | Aviso en el chat de no introducir datos personales + privacidad y contrato |

### 2.3. Infraestructura, base de datos, logs y copias de seguridad (acceso exclusivo del responsable)

| Recurso / Herramienta | Evidencia en codigo / docs | Datos personales accesibles | Trazabilidad actual | Valoracion | Recomendacion de aviso |
|---|---|---|---|---|---|
| Servidor de produccion (SSH, Docker, PostgreSQL directo, `grant_platform_admin.py`, `seed.py`) | `backend/models.py`, `backend/scripts/grant_platform_admin.py`, `backend/seed.py` | Acceso total a todas las tablas (`users`, `hashed_password`, `otp_secret` cifrado con `ENCRYPTION_KEY`, `google_sub`, `user_sessions` con IPs, `work_logs`, `audit_logs`, `support_reports`, `push_subscriptions`) | Solo `user.platform_admin_granted` en `seed.py` y `grant_platform_admin.py` | Necesario (operacion por responsable unico); Restringir mediante protocolo de acceso por incidencia, SSH seguro y custodia separada de `ENCRYPTION_KEY` | Contrato de encargado (clausulas 6 y 7) |
| Copias automaticas `pgbackups` | `docs/operaciones/backups.md` | Volcado completo de la BD de produccion en `/mnt/nas_backups/clases-vesotel` (NFS desde NAS `<NAS>:/Backup_docker`), retencion 7 diarios / 4 semanales / 3 mensuales, SQL plano gzip **sin cifrado a nivel de fichero** | Logs del contenedor `ski-saas-prod-pgbackups` | Necesario; Restringir anadiendo cifrado en reposo y verificando control de acceso a la NAS | Contrato de encargado y `/terminos` |
| Copias `pre-migrate/`, `clases-vesotel-antiguo` y `~/backups-manual/` | `docs/operaciones/backups.md`, `backend/scripts/migrate_con_backup.sh` | Volcados completos de BD sin politica de borrado automatico (`pre-migrate/` "No se borra nunca") | Ninguna | Restringir definiendo retencion maxima y purga periodica | Contrato de encargado (clausula 13) |
| `scripts/sync_db.sh` (copia de produccion a local) | `scripts/sync_db.sh` | Ejecuta `pg_dump` remoto por SSH (`StrictHostKeyChecking=no`) y restaura toda la BD de produccion **sin anonimizar** en el contenedor PostgreSQL local (`ski_dev-postgres`). Destino: volumen Docker local del equipo del responsable, sin cifrado especifico ni caducidad automatica, replicando todas las tablas con PII real | Ninguna | Eliminar copia de datos reales sin anonimizar (sustituir por volcado anonimizado que elimine sesiones/tokens/push/soporte y enmascare PII, o retirar el script y usar `docs/operaciones/datos-de-prueba.md`) | No debe normalizarse en contrato; uso excepcional ante incidencia grave exige borrado inmediato posterior |
| `scripts/sync_to_prod.sh` | `scripts/sync_to_prod.sh` | Permite volcar BD local a produccion y guarda `backup_prod_YYYYMMDD_HHMMSS.sql` en claro en el directorio de trabajo local | Ninguna | Eliminar (riesgo critico de sobrescritura y copia local de PII en claro) | No aplica tras retirarlo |
| Logs de Nginx, backend y Redis | `gateway/nginx.conf`, `backend/main.py` | Nginx registra IP real y rutas (salvo `/api/v2/calendar-feed/`, `access_log off`); backend registra metodo, ruta redactada y `request_id`; Redis guarda hashes SHA-256 de correo en rate limit (`R-ACC-90`), `jti` en lista negra y cache | Rotacion estandar del contenedor/host (no definida en repo) | Necesario (seguridad); Restringir fijando rotacion y retencion maxima de logs | Privacidad (interes legitimo en seguridad) |

---

## 3. Necesidad, minimizacion y reglas de acceso propuestas

Conforme al principio de minimizacion de datos (art. 5.1.c RGPD), el PA debe gestionar cuentas globales, empresas, suscripciones y soporte tecnico sin acceder de forma rutinaria ni no auditada a turnos, importes, descripciones o tarifas de los monitores de las escuelas.

Para alinear el codigo con este criterio y completar `ADR-0012` (sin reabrir el diseno de la suplantacion de solo lectura de 10 minutos), se proponen en `docs/dominio/acceso.md` tres reglas con estado `Confirmar`:

1. **`R-ACC-101`**: prohibir que el PA cree, edite, recalcule o borre turnos, edite tarifas de miembros o envie difusiones push en rutas operativas (`/api/v2/work-logs...`, `/api/v2/companies/{id}/members/{uid}/rates`, `/api/v2/companies/{id}/notifications/broadcast`), respondiendo `403`.
2. **`R-ACC-102`**: prohibir la lectura directa por el PA de turnos, resumenes, informes, facturacion, dashboard y partes diarios (`/api/v2/work-logs...`, `/api/v2/companies/{id}/dashboard-summary`, `/api/v2/companies/{id}/daily-report`), canalizando cualquier soporte operativo a traves de la suplantacion de solo lectura auditada (`R-ACC-66` a `R-ACC-68`). Si el responsable confirma esta regla, debera revisarse el alcance de `R-ACC-58` y `R-ACC-62` respecto al PA.
3. **`R-ACC-103`**: exigir un motivo no vacio (`reason`, maximo 500 caracteres) al iniciar una suplantacion (`POST /api/v2/admin/impersonate/{user_id}`), registrandolo en `impersonation.started` junto con la caducidad prevista (`expires_at`).

Si se confirman estas reglas junto con la politica de retencion y supresion, conviene documentar la decision tecnica en un ADR futuro (en issue de seguimiento).

---

## 4. Rol RGPD y base juridica (contraste con `legal-config.ts` y contrato)

### 4.1. Datos del titular verificados

Los datos vigentes en `frontend/src/lib/legal-config.ts` son:
- **Titular**: `Vesotel Soporte y Telecomunicaciones, S.L.`
- **NIF**: `B21887302`
- **Domicilio**: `Calle López de Hoyos 38, 28006 Madrid`
- **Registro**: `Registro Mercantil de Madrid, hoja 868814`
- **Contacto**: `NEXT_PUBLIC_CONTACT_EMAIL` o `hola@vesotel.com`
- **Nombre comercial del servicio**: `Vesotel Jornadas`

### 4.2. Roles RGPD por escenario

| Escenario | Responsable del tratamiento | Encargado del tratamiento | Base juridica principal | Encaje actual en textos |
|---|---|---|---|---|
| **B2B — Escuela cliente gestionada o con equipo** | La escuela cliente (para datos de empleados, monitores, tarifas, turnos, invitaciones y avisos) | `Vesotel Soporte y Telecomunicaciones, S.L.` (art. 28 RGPD) | La determina la escuela (relacion laboral/mercantil); ejecucion del contrato de servicio entre escuela y Vesotel S.L. | Cubierto en `/privacidad`, `/terminos` y `contrato-encargado-tratamiento.md` |
| **B2B — Datos propios de plataforma y seguridad** | `Vesotel Soporte y Telecomunicaciones, S.L.` | Subencargados de infraestructura / correo / analitica (si aplica) | Ejecucion del contrato con la escuela (art. 6.1.b) e interes legitimo en seguridad y auditoria (art. 6.1.f) | Cubierto en `/privacidad`, pero falta detallar el acceso del PA y la retencion |
| **B2C — Alta publica individual (empresa autonoma gratuita, `R-ACC-75`, `R-ACC-80`)** | `Vesotel Soporte y Telecomunicaciones, S.L.` | Subencargados de infraestructura / correo / Google OAuth / IA (si aplica) | Ejecucion del contrato / condiciones del servicio (art. 6.1.b RGPD); interes legitimo en seguridad (art. 6.1.f) | **No cubierto**: `/privacidad` y `/terminos` asumen siempre una escuela cliente distinta del usuario |

**Punto a validar por el abogado / DPO**: cuando un trabajador autonomo en cuenta gratuita (B2C) introduce datos de terceros (por ejemplo, nombres de alumnos en `work_logs.description`), determinar si Vesotel S.L. actua como encargado respecto a esos datos de terceros y si basta una clausula simplificada en `/terminos`.

### 4.3. Contraste con `docs/legal/contrato-encargado-tratamiento.md`

1. **Clausula 1 (Partes) y 17 (Firma)**: siguen con `PENDIENTE_DE_RELLENAR` para los datos del Encargado cuando ya estan cerrados en `frontend/src/lib/legal-config.ts`. Conviene pre-rellenar denominacion social, NIF, domicilio y datos registrales de Vesotel S.L.
2. **Clausula 4.2 (Categorias de datos)**: faltan `google_sub`, invitaciones por correo (`company_invitations`), verificacion de correo (`email_verification_tokens`), reportes de soporte (`support_reports`), suscripciones y preferencias Web Push (`push_subscriptions`, `push_preferences`) y tokens del feed iCal (`calendar_feed_tokens`).
3. **Clausula 3 y 5 (Acceso del PA por soporte)**: conviene explicitar que el personal autorizado del Encargado puede acceder a la cuenta en modo suplantacion de solo lectura (maximo 10 minutos, auditada) unicamente para soporte tecnico o resolucion de incidencias a peticion o en interes de la Responsable.
4. **Clausula 8 (Subencargados)**: falta completar proveedor de hosting y correo SMTP reales, anadir Google OAuth (si la escuela permite acceso con Google) y Anthropic (si el asistente IA esta activo en produccion).

---

## 5. Transparencia y avisos

| Superficie / Documento | A quien informa | Estado actual | Cambio necesario | Requiere abogado |
|---|---|---|---|---|
| `/privacidad` (`frontend/src/app/(legal)/privacidad/page.tsx`) | Visitantes, escuelas y usuarios | Solo contempla modelo B2B; omite acceso del PA/suplantacion, Google OAuth, Web Push, soporte, feed iCal, Anthropic y retencion concreta | Incorporar modalidad B2C, seccion especifica sobre acceso del PA y suplantacion, nuevos tratamientos/proveedores y plazos de conservacion | Si (redaccion final y bases juridicas) |
| `/terminos` (`frontend/src/app/(legal)/terminos/page.tsx`) | Escuelas y usuarios | No regula el alta publica B2C, ni el uso del asistente IA, ni los limites del acceso de soporte del PA, ni el feed iCal publico por token | Anadir clausulas de alta B2C, acceso de soporte del PA, responsabilidad sobre enlaces del feed iCal y uso del asistente IA | Si |
| `/cookies` (`frontend/src/app/(legal)/cookies/page.tsx`) | Visitantes y usuarios | Desactualizada respecto al codigo (faltan 4 cookies y 5 claves `localStorage`; lista 2 claves inexistentes o residuales) | Actualizar tablas con la realidad tecnica verificada (seccion 10.2) | Si (criterio sobre PostHog y `localStorage`) |
| `docs/legal/contrato-encargado-tratamiento.md` | Escuelas clientes (B2B) | Base solida art. 28 RGPD, pero sin datos fijos de Vesotel S.L., sin mencion al acceso de soporte/suplantacion y con lista incompleta de datos y subencargados | Pre-rellenar datos del Encargado, detallar soporte/suplantacion y completar tabla de datos y subencargados | Si |
| `ViewAsBanner` (`frontend/src/components/view-as-banner.tsx`) | Solo al PA durante suplantacion | Muestra banner ambar al PA con boton de salida | Mantener; valorar registro de suplantaciones visible para el manager de la escuela o aviso por correo al usuario suplantado | Si (valorar necesidad de aviso activo) |
| Interfaz del asistente IA | Usuario autenticado | No advierte de no introducir datos personales de terceros en la consulta | Mostrar aviso breve visible junto al campo de pregunta ("No introduzcas datos personales propios ni de alumnos o companeros") | No (recomendacion directa de minimizacion) |
| Formulario de soporte y feed iCal | Usuario autenticado | Sin aviso especifico sobre envio a `SUPPORT_EMAIL` ni sobre el caracter de credencial al portador de la URL `.ics` | Anadir microtexto informativo en ambos dialogos | No |

---

## 6. Trazabilidad (`audit_logs`)

### 6.1. Estado actual verificado

`backend/audit.py` define unas treinta constantes `AuditAction` (y `backend/src/audit/infrastructure/audit_query_repository.py` mantiene 5 acciones heredadas en `LEGACY_ACTIONS`). Todas las escrituras auditadas comparten transaccion con el cambio (`R-AUD-01`). Solo el PA puede consultar y purgar `audit_logs` (`R-AUD-06`, `R-AUD-28`).

### 6.2. Huecos detectados

1. **Altas y ediciones de usuario por PA**: `CreateUserUseCase` sin `company_id` no audita; `UpdateUserUseCase` no audita cambios de `email`, `first_name`, `last_name` ni degradacion de `role`.
2. **Restablecimiento forzado de contrasena por PA**: `ResetUserPasswordUseCase` no audita.
3. **Suscripciones y catalogo de modulos**: `backend/routers/v2/admin/modules.py` no audita altas ni cambios de suscripciones (afectan a acceso y facturacion).
4. **Suplantacion sin motivo ni evento de expiracion**: `ImpersonateUserUseCase` no exige ni guarda `reason`; si el token expira a los 10 minutos sin pulsar salir, no existe evento `impersonation.ended`.
5. **Turnos escritos por PA y `view_as`**: no dejan rastro alguno hoy (`R-AUD-27` y `SwitchScopeUseCase`); deben eliminarse (`R-ACC-101`, `ADR-0012`).
6. **Lecturas sensibles del PA**: ninguna lectura del PA (`GET /api/v2/admin/users/{id}`, `/companies`, `/audit-logs`, `/support-reports`) queda registrada.
7. **Gobierno de `audit_logs`**: el mismo PA al que se audita puede purgar cualquier evento anterior a una fecha sin plazo minimo de bloqueo (`PurgeAuditLogsUseCase` solo excluye `audit.purged`), y las escuelas (Responsables) no tienen acceso de consulta a los eventos que afectan a su empresa (pese a la clausula 14 del contrato).

### 6.3. Propuesta de trazabilidad y retencion

- **Retencion recomendada**: conservar `audit_logs` durante un plazo definido (p. ej. 24 meses para eventos operativos y de seguridad, o el plazo que valide el asesor) con bloqueo de purga manual sobre los eventos recientes (p. ej. ultimos 12 meses).
- **Transparencia B2B**: valorar endpoint de solo lectura para que el `manager` de una escuela consulte los eventos de auditoria de su `company_id` (incluidas suplantaciones sobre sus miembros), coherente con la clausula 14 del contrato.

---

## 7. Conservacion, supresion y derechos ARSULIPO

### 7.1. Plazos de retencion verificados en codigo

| Tabla / Almacen | Plazo actual en codigo | Referencia | Valoracion |
|---|---|---|---|
| `user_sessions` | Limpieza automatica cada 24 h de sesiones revocadas o caducadas hace mas de 7 dias | `backend/main.py:perform_session_cleanup` | Adecuado |
| `notification_events` | Borrado oportunista por lotes de registros > 90 dias | `notification_policy.py:26`, `dispatch_notification.py` | Adecuado |
| `email_verification_tokens` y `company_invitations` | Sin limpieza automatica de tokens/invitaciones caducados o usados | `backend/models.py` | Anadir limpieza periodica (p. ej. 30 dias tras caducidad) |
| `users`, `companies`, `company_members`, `work_logs`, `support_reports`, `push_subscriptions`, `audit_logs` | Conservacion indefinida (sin purga automatica ni borrado de usuario) | `backend/models.py`, `delete_company.py` | Insuficiente para RGPD (art. 5.1.e y 17) |
| Backups `pgbackups` | 7 diarios, 4 semanales, 3 mensuales (~90 dias maximo) | `docs/operaciones/backups.md` | Adecuado, pendiente cifrado |
| Backups `pre-migrate/` y `clases-vesotel-antiguo` | Sin borrado automatico ("No se borra nunca") | `docs/operaciones/backups.md` | Fijar retencion maxima y purga |

### 7.2. Baja de empresa o usuario y derechos ARSULIPO

- **Supresion y baja de empresa**: `DeleteCompanyUseCase` impide borrar empresas con miembros, turnos o suscripciones. Tampoco existe caso de uso para borrar o anonimizar un `User` ni para exportar los datos de un usuario o empresa en formato estructurado (art. 20 RGPD, clausula 13 del contrato).
- **Atencion de derechos**:
  - En cuentas **B2B (escuela)**: conforme a la clausula 10 del contrato y `/privacidad`, si un trabajador o monitor escribe a `hola@vesotel.com`, Vesotel S.L. debe remitir la solicitud a la escuela (Responsable) sin demora y asistirla tecnicamente.
  - En cuentas **B2C (alta publica)** y datos propios de la plataforma: Vesotel S.L. responde directamente como Responsable en el plazo legal de 1 mes (art. 12.3 RGPD).

---

## 8. Seguridad (art. 32), brechas, RAT, DPO y EIPD

### 8.1. Medidas tecnicas y organizativas (art. 32 RGPD)

- **Implantadas y verificadas**:
  - Contrasenas con `bcrypt` (`backend/auth.py`).
  - JWT firmados con RSA (`RS256`) en cookies `HttpOnly`, `Secure`, `SameSite=Lax`, con lista negra `jti` en Redis (`backend/auth.py`).
  - Secretos TOTP (`otp_secret`) cifrados con Fernet (`ENCRYPTION_KEY`) y proteccion anti-fuerza bruta/replay en Redis (`backend/auth.py`).
  - Aislamiento multiempresa por token (`cid`) y comprobaciones anti-enumeracion (`R-ACC-61`, `R-ACC-89`).
  - Tokens de verificacion, invitacion, feed iCal y `refresh_token` almacenados solo como hash SHA-256 (`backend/models.py`, `backend/auth.py`).
  - Limitacion de tasa en Nginx y Redis (`ADR-0011`) y redaccion del token del feed iCal en logs (`R-ACC-100`).
- **Pendientes recomendadas**:
  - 2FA obligatorio para cuentas con rol PA.
  - Retirada o anonimizacion de `scripts/sync_db.sh` y retirada de `scripts/sync_to_prod.sh`.
  - Cifrado en reposo de copias de seguridad en NAS y ensayo real del procedimiento de restauracion (`docs/operaciones/backups.md` 4.3).
  - Eliminacion de la cache Redis de 60 s de membresias (`R-ACC-79`) para revocacion inmediata de permisos (descartada/aplazada el 2026-12-11 en #397; se mantiene la cache con invalidacion inmediata R-ACC-21 y R-ACC-22).
  - Politica de rotacion y retencion de logs de Nginx y contenedores Docker.

### 8.2. Procedimiento de notificacion de brechas (arts. 33-34 RGPD y clausula 11)

Actualmente no existe un procedimiento documentado de gestion de brechas. Se recomienda aprobar un protocolo sencillo con:
1. Deteccion, contencion y registro interno de incidentes (incluso los no notificables, art. 33.5 RGPD).
2. Evaluacion de riesgo sobre datos personales en las primeras 24 horas.
3. **Como Encargado (B2B)**: notificacion a las escuelas afectadas en un maximo de **48 horas** desde el conocimiento (coherente con la recomendacion de la clausula 11 de `contrato-encargado-tratamiento.md`).
4. **Como Responsable (B2C / datos propios)**: notificacion a la AEPD en un maximo de **72 horas** si existe riesgo para derechos y libertades (art. 33) y comunicacion a los interesados si el riesgo es alto (art. 34).

### 8.3. RAT, DPO y EIPD (a validar por el abogado)

- **Registro de Actividades de Tratamiento (RAT, art. 30 RGPD)**: **obligatorio** al realizar tratamientos no ocasionales (datos laborales, cuentas, seguridad), tanto en calidad de Responsable (art. 30.1) como de Encargado por cuenta de las escuelas (art. 30.2).
- **Delegado de Proteccion de Datos (DPO, art. 37 RGPD)**: a priori **no obligatorio** por volumen y naturaleza del negocio actual, salvo que el asesor aprecie observacion habitual y sistematica a gran escala.
- **Evaluacion de Impacto (EIPD, art. 35 RGPD)**: a priori no obligatoria para la gestion ordinaria de jornadas; **validar con el asesor** si la combinacion de grabacion de sesiones (PostHog) + seguimiento de actividad laboral + uso de asistente IA requiere EIPD previa o se evita desactivando session replay en cuentas laborales.

---

## 9. Terceros, subencargados y transferencias internacionales

| Proveedor / Servicio | Evidencia en codigo | Datos tratados | Ubicacion / Transferencia internacional | Reflejado hoy en `/privacidad` y contrato | Accion requerida |
|---|---|---|---|---|---|
| Alojamiento de servidores y NAS de backups | `docs/operaciones/backups.md`, `legal-config.ts` | Toda la base de datos y logs | No verificable desde el repo (depende de infraestructura real del titular) | Indeterminado por categoria en `/privacidad`; `PENDIENTE_DE_RELLENAR` en contrato | Completar datos reales en contrato y confirmar ubicacion EEE |
| Proveedor de correo SMTP (`FastMail` / `aiosmtplib`) | `backend/email_utils.py` (`MAIL_SERVER`, defecto `smtp.gmail.com`) | Correo de destinatario, nombre/invitador, empresa, enlaces de verificacion/reset/invitacion, avisos de turno y reportes de soporte | Depende del proveedor SMTP configurado en produccion | `/privacidad` solo menciona "correos de restablecimiento de contrasena"; contrato `PENDIENTE_DE_RELLENAR` | Actualizar `/privacidad` con todos los tipos de correo y completar proveedor en contrato |
| PostHog (analitica y grabacion de sesiones) | `frontend/src/components/providers.tsx`, `AuthContext.tsx` | `user.id`, `role`, `company_id`, `company_name` (nombre de la empresa; si empieza por `Empresa de ` o el usuario es el worker unico de una empresa autonoma, `usuario`), URLs saneadas, grabacion DOM con datos sensibles enmascarados (si `NEXT_PUBLIC_POSTHOG_KEY` esta activo) | Servidor en UE (`eu.i.posthog.com`), matriz en EE. UU. (a confirmar con el proveedor) | Citado en ambos | Validar consentimiento/interes legitimo con abogado |
| Anthropic — Asistente IA (`ClaudeCliAssistant`) | `backend/src/assistant/infrastructure/claude_cli_assistant.py`, `docs/operaciones/asistente.md` | Rol, pregunta del usuario e historial de conversacion + docs `.md` estaticos | EE. UU. (Anthropic); hoy usa token de suscripcion (`CLAUDE_CODE_OAUTH_TOKEN`); ausencia de DPA comercial a confirmar con el proveedor | **Omitido** en `/privacidad`, `/terminos` y contrato | Migrar a API comercial con DPA/SCC o desactivar en produccion; anadir a textos legales |
| Google OAuth (OpenID Connect) | `backend/src/access/infrastructure/google_oauth_provider.py`, `routers/v2/oauth.py` | `sub` (`google_sub`), `email`, `email_verified`, `given_name`, `family_name` | EE. UU. (Google LLC, Marco de Privacidad UE-EE. UU. / SCC) | **Omitido** en `/privacidad` y contrato | Documentar en `/privacidad` y valorar en contrato si se ofrece a escuelas |
| Servicios Push de navegadores (`FCM`, `Mozilla`, `Apple`, `Windows`) | `backend/src/push/domain/entities/push_subscription.py` (`ALLOWED_PUSH_HOSTS`) | Endpoint de suscripcion del dispositivo y carga cifrada (RFC 8291, sin PII en texto de plantilla `R-AUD-35`) | Global / EE. UU. segun navegador elegido por el usuario | **Omitido** en `/privacidad` y contrato | Documentar en `/privacidad` y contrato (transmision cifrada de extremo a extremo) |
| Clientes de calendario externos (feed iCal) | `backend/routers/v2/calendar_feed.py` | Fechas, horas, tipo y `description` de turnos (sin importes, `R-ACC-98`) | Depende del proveedor de calendario elegido por el usuario | **Omitido** en `/privacidad` y `/terminos` | Informar al usuario al generar el enlace `.ics` y documentar en `/privacidad` y `/terminos` |
| WhatsApp / Meta (landing) | `frontend/src/app/(legal)/privacidad/page.tsx` | Datos enviados voluntariamente por el usuario si elige WhatsApp | EE. UU. (Meta) | Cubierto en `/privacidad` (en curso `#400` para retirar "Pide una demo") | Alinear tras resolverse `#400` |

---

## 10. Revision de los puntos pendientes en `docs/legal/README.md`

### 10.1. PostHog y consentimiento

- **Comprobado en codigo** (`frontend/src/components/providers.tsx`, `AuthContext.tsx`): solo se activa si `NEXT_PUBLIC_POSTHOG_KEY` tiene valor; usa `persistence: "memory"` (no instala cookies ni escribe en `localStorage`); identifica al usuario con `user.id`, `role`, `company_id` y `company_name` (`posthog.identify`; el nombre se obtiene con `GET /v2/companies/{id}` en silencio; si el nombre empieza por `Empresa de ` o el usuario es el worker unico de una empresa autonoma (nombre libre, #495) se envia el valor generico `usuario` en lugar del nombre, porque las empresas unipersonales por defecto se llaman "Empresa de <Nombre> <Apellido>"); enmascara las entradas y los elementos marcados con `data-sensitive` (`maskAllInputs: true`, `maskTextSelector: "[data-sensitive]"`); desactiva la grabacion de sesiones en las rutas de `frontend/src/lib/posthog.ts`, incluidas `/invitations/accept`, `/profile` y `/admin`; no graba hasta conocer la sesion ni cuando `user.isImpersonated` es `true` (tras una suplantacion no vuelve a grabar hasta recargar la pagina; las demas pestanas abiertas dejan de grabar al recibir el aviso de la pestana que inicia la suplantacion (`BroadcastChannel`) o al revalidar `/v2/me` al recuperar el foco; con `user.isImpersonated` no se llama a `posthog.identify` y se descartan todos los eventos en `before_send` (tambien los anteriores a resolver la sesion, como el `$pageview` inicial), no se envian marcados: decision del usuario en #509); no captura eventos de los elementos pulsados (`autocapture`, `rageclick`, `capture_dead_clicks`, `capture_heatmaps` y web vitals desactivados), enmascara los parametros `token` y `next` (`mask_personal_data_properties`), y elimina query y hash de las URL de los eventos, incluidas las de entrada de sesion.
- **Configuracion del proyecto en PostHog**: no configurar URL triggers de grabacion; el grabador recibe la URL sin sanear como `matchedUrl`.
- **Para validar por el abogado / DPO**:
  1. Si la lectura tecnica del DOM para session replay entra en el ambito del art. 22.2 LSSI / Directrices CEPD 2/2023 aun sin cookies ni `localStorage` persistente.
  2. Si el interes legitimo basta para grabar sesiones de empleados/monitores de una escuela cliente (B2B) o si debe pedirse consentimiento / desactivarse en cuentas B2B.

### 10.2. Almacenamiento local tecnico (`localStorage`) y cookies

Contraste entre `frontend/src/app/(legal)/cookies/page.tsx` y el codigo actual:

| Elemento | Tipo | Estado en codigo | Estado en `/cookies` | Accion recomendada |
|---|---|---|---|---|
| `access_token` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente (30 min; 5 min 2FA; 10 min suplantacion) | Listada (falta mencionar 10 min en suplantacion) | Actualizar duracion |
| `refresh_token` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente (30 dias desde el ultimo uso; 10 min en suplantacion) | Listada | Mantener |
| `admin_access_token` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente durante suplantacion (`routers/v2/admin/users.py`) | **Falta** | Anadir a tabla de cookies tecnicas |
| `admin_refresh_token` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente durante suplantacion (`routers/v2/admin/users.py`) | **Falta** | Anadir a tabla de cookies tecnicas |
| `google_oauth_state` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente (10 min, `routers/v2/oauth.py`) | **Falta** | Anadir a tabla de cookies tecnicas |
| `google_oauth_next` | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` | Presente (10 min, `routers/v2/oauth.py`) | **Falta** | Anadir a tabla de cookies tecnicas |
| `lastCompanyId` | `localStorage` | Presente (`frontend/src/lib/last-company.ts`) | Listada | Mantener |
| `dataTable-visibility-*` | `localStorage` | Presente (`frontend/src/components/ui/data-table.tsx`) | Listada | Mantener |
| `admin_companies_view_mode` | `localStorage` | Presente (`CompaniesPageClient.tsx`) | Listada | Mantener |
| `dashboardPeriod:<companyId>` | `localStorage` | Presente (`frontend/src/lib/dashboard-period.ts`) | **Falta** | Anadir a tabla de `localStorage` |
| `push_subscription_id` | `localStorage` | Presente (`push-settings.tsx`, `AuthContext.tsx`) | **Falta** | Anadir a tabla de `localStorage` |
| `tutorial-seen:<userId>` | `localStorage` | Presente (`frontend/src/lib/help/tutorial.ts`) | **Falta** | Anadir a tabla de `localStorage` |
| `install-guide-seen:<userId>` | `localStorage` | Presente (`frontend/src/lib/help/tutorial.ts`) | **Falta** | Anadir a tabla de `localStorage` |
| `push-invitation-seen:<userId>:<companyId>` | `localStorage` | Presente (`push-preferences.tsx`) | **Falta** | Anadir a tabla de `localStorage` |
| `calendar_hours_preference` | `localStorage` | **No existe en codigo** | Listada | Eliminar de `/cookies` |
| `device_token` | `localStorage` | Solo lectura residual en `AuthContext.tsx:181`; nunca se escribe | Listada | Retirar lectura residual en codigo y eliminar de `/cookies` |

### 10.3. Aceptacion de terminos durante el alta

- **Estado real comprobado** (`frontend/src/app/(auth)/register/page.tsx` y `backend/routers/v2/auth_schemas.py`):
  - El formulario de registro por correo muestra una casilla obligatoria en cliente ("He leido y acepto los terminos de uso y la politica de privacidad"), pero el dato **no se envia** a `POST /api/v2/auth/register` ni se persiste en base de datos (sin fecha ni version de texto aceptado).
  - El boton "Continuar con Google" en `/register` redirige directamente a Google OAuth **sin comprobar ni exigir** esa casilla.
  - Los usuarios dados de alta mediante invitacion o por el PA no tienen flujo ni registro de aceptacion de terminos y privacidad.
- **Cambio necesario**: registrar en BD la aceptacion (`terms_accepted_at`, `terms_version`) tanto en registro por correo como en Google OAuth y aceptacion de invitacion.

---

## 11. Lista cerrada de cambios en textos legales y contrato de encargado

### 11.1. Cambios factuales (no dependen de criterio juridico complejo, aunque deben revisarse despues)

1. **`frontend/src/app/(legal)/cookies/page.tsx`**: anadir `admin_access_token`, `admin_refresh_token`, `google_oauth_state`, `google_oauth_next`, `dashboardPeriod:*`, `push_subscription_id`, `tutorial-seen:*`, `install-guide-seen:*` y `push-invitation-seen:*`; eliminar `calendar_hours_preference` y `device_token` (tras limpiar la lectura residual); indicar duracion de 10 min en suplantacion.
2. **`docs/legal/contrato-encargado-tratamiento.md`**: pre-rellenar los datos fijos del Encargado tomados de `frontend/src/lib/legal-config.ts`; completar las categorias de datos de la clausula 4.2 (`google_sub`, invitaciones, verificacion de correo, reportes de soporte, suscripciones/preferencias push, tokens iCal).

### 11.2. Cambios que requieren validacion del abogado o DPO

1. **`frontend/src/app/(legal)/privacidad/page.tsx`**:
   - Incorporar la modalidad B2C (alta publica gratuita) con Vesotel S.L. como Responsable y su base juridica.
   - Explicar el acceso del administrador de plataforma (soporte tecnico, suplantacion de solo lectura de 10 min auditada, logs de auditoria y seguridad).
   - Actualizar la lista de correos enviados por SMTP, Google OAuth, servicios Web Push, feed iCal y (si se mantiene) asistente IA con Anthropic y su transferencia internacional.
   - Concretar plazos de conservacion por categoria de datos.
2. **`frontend/src/app/(legal)/terminos/page.tsx`**:
   - Cubrir el alta publica B2C, la aceptacion de terminos en Google OAuth e invitaciones, el alcance del soporte por PA, la responsabilidad sobre el enlace privado del feed iCal y las reglas de uso del asistente IA.
3. **`docs/legal/contrato-encargado-tratamiento.md`**:
   - Regular expresamente en las clausulas 3 y 5 el acceso del PA para soporte mediante suplantacion de solo lectura auditada y la prohibicion de modificar turnos o tarifas salvo instruccion documentada.
   - Completar tabla de subencargados (clausula 8) y transferencias internacionales (clausula 9) con proveedor de hosting, SMTP, PostHog, Google OAuth (si aplica) y Anthropic (si aplica).
   - Validar plazos de `PENDIENTE_DE_RELLENAR` recomendados por defecto (preaviso de subencargados, plazo de devolucion/supresion tras terminacion, ley y jurisdiccion).
4. **Actualizacion de fecha**: actualizar `LEGAL_LAST_UPDATED` en `frontend/src/lib/legal-config.ts` cuando se publiquen los cambios en `/privacidad`, `/cookies` y `/terminos`.

---

## 12. Issues de seguimiento propuestas, puntos para el asesor y limites

### 12.1. Issues de seguimiento propuestas (fuera del alcance de `#406`)

Decision del responsable (2026-12-12): no se crean issues en esta entrega. Cada fila es una **pregunta abierta** que se convierte en issue tras la validacion con el asesor, o antes si no depende de el (columna "Depende de abogado"). Los identificadores `S-xx` son internos de este documento:

| ID | Titulo propuesto | Tipo / Area | Prioridad | Depende de abogado | Relacion con existentes |
|---|---|---|---|---|---|
| `S-01` | Eliminar o anonimizar `scripts/sync_db.sh` y retirar `scripts/sync_to_prod.sh` | `tipo/chore`, `area/infra`, `area/legal` | Alta | No | - |
| `S-02` | Regularizar asistente IA (Anthropic): aviso en chat y migracion a API comercial con DPA o desactivacion | `tipo/fix`, `area/backend`, `area/legal` | Alta | Parcial (DPA/SCC) | - |
| `S-03` | Retirar modo `view_as` heredado y bypass operativo del PA (`R-ACC-101`, `R-ACC-102`, exigir `company_id` en `GET /work-logs`) | `tipo/fix`, `area/backend`, `area/dominio` | Alta | No | Completa `ADR-0012` |
| `S-04` | Exigir `reason` obligatorio en suplantacion (`R-ACC-103`), registrar expiracion y valorar excluir `/auth/sessions` | `tipo/feat`, `area/backend`, `area/dominio` | Media | Parcial (aviso a escuela/usuario) | - |
| `S-05` | Cerrar huecos de auditoria del PA (`user.created`, `user.updated`, reset de clave, suscripciones) y fijar retencion/bloqueo de purga en `audit_logs` | `tipo/feat`, `area/backend` | Media | Parcial (plazo retencion y vista B2B) | - |
| `S-06` | Ocultar `rates_config` en listados administrativos generales de empresas, usuarios y miembros | `tipo/fix`, `area/backend` | Media | No | - |
| `S-07` | Exigir verificacion en dos pasos (2FA) obligatoria para cuentas con rol PA | `tipo/feat`, `area/backend`, `area/frontend` | Media | No | - |
| `S-08` | Implementar exportacion, borrado/anonimizacion de usuarios y baja efectiva de empresas con datos | `tipo/feat`, `area/backend`, `area/dominio` | Media | Parcial (plazos legales) | - |
| `S-09` | Automatizar retencion de tokens/invitaciones/soporte y backups (`pre-migrate/`), cifrar backups en NAS y ensayar restauracion (`backups.md` 4.3) | `tipo/chore`, `area/infra` | Media | Parcial (plazos) | - |
| `S-10` | Persistir aceptacion de terminos y privacidad en BD en registro, Google OAuth e invitaciones | `tipo/feat`, `area/backend`, `area/frontend` | Media | No | - |
| `S-11` | Actualizar `/cookies` con cookies y `localStorage` reales y retirar lectura residual de `device_token` | `tipo/fix`, `area/frontend`, `area/legal` | Baja | No | - |
| `S-12` | Actualizar `/privacidad`, `/terminos` y `contrato-encargado-tratamiento.md` tras validacion juridica | `tipo/docs`, `area/legal` | Media | Si | `#400` |
| `S-13` | Ajustar PostHog segun criterio del asesor (consentimiento; la exclusion de `/invitations/accept` y de la suplantacion ya esta hecha, `#479` y `#481`) | `tipo/fix`, `area/frontend`, `area/legal` | Media | Si | - |
| `S-14` | Elaborar Registro de Actividades de Tratamiento (RAT) y procedimiento de notificacion de brechas (48 h / 72 h) | `tipo/docs`, `area/legal` | Media | Si | - |

### 12.2. Checklist consolidado para validar con abogado o DPO

1. **Modalidad B2C gratuita**: confirmar tratamiento como Responsable y si los datos de terceros en `description` exigen clausula de encargo simplificada en `/terminos`.
2. **Suplantacion y acceso del PA**: validar suficiencia de la suplantacion de solo lectura de 10 minutos auditada (`ADR-0012` + `R-ACC-103`) y si procede notificar o dar consulta de auditoria a la escuela/usuario suplantado.
3. **PostHog (sin cookies, persistencia en memoria)**: validar si requiere banner de consentimiento (Directrices CEPD 2/2023) y si el interes legitimo cubre la grabacion de sesiones de empleados B2B.
4. **`localStorage` tecnico**: validar exencion de consentimiento de las 8 claves reales listadas en la seccion 10.2.
5. **Anthropic (asistente IA)**: validar requisitos de DPA y transferencias internacionales (SCC / DPF) para reanudar o mantener el servicio en produccion.
6. **Plazos de retencion**: fijar duracion concreta para `audit_logs`, `support_reports`, cuentas inactivas y backups `pre-migrate/`.
7. **EIPD y DPO**: confirmar que no es obligatorio designar DPO ni realizar EIPD (o definir alcance si se mantiene session replay con PostHog).
8. **Contrato de encargado (`docs/legal/contrato-encargado-tratamiento.md`)**: validar redaccion final, clausulas de soporte/suplantacion y valores por defecto para los campos `PENDIENTE_DE_RELLENAR`.

### 12.3. Alcance verificado y limites de la auditoria

- **Verificado en este repositorio**: politicas de acceso (`backend/access_policy.py`, `backend/routers/deps.py`), modelos de datos (`backend/models.py`), routers y esquemas v2 (`backend/routers/v2/`), casos de uso de acceso/empresa/membresia/auditoria/soporte/push/asistente, auditoria (`backend/audit.py`), scripts (`scripts/sync_db.sh`, `scripts/sync_to_prod.sh`), configuracion del gateway (`gateway/nginx.conf`), textos legales y configuracion frontend (`frontend/src/app/(legal)/`, `frontend/src/lib/legal-config.ts`, `providers.tsx`, `AuthContext.tsx`, `register/page.tsx`) y documentacion de dominio y operaciones (`docs/dominio/`, `docs/legal/`, `docs/operaciones/backups.md`, `docs/operaciones/asistente.md`, `ADR-0012`).
- **No verificable desde el repositorio**: valores reales de entorno y secretos en produccion (Komodo / `.env`), identidad real del proveedor de alojamiento y del servidor SMTP configurado en produccion, si `NEXT_PUBLIC_POSTHOG_KEY` o `CLAUDE_CODE_OAUTH_TOKEN` estan activos hoy en produccion, reglas reales de firewall/SSH/NAS y rotacion de logs en el servidor de produccion, contratos/DPAs firmados con proveedores ni validacion juridica formal por abogado o DPO.
