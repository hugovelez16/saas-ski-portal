# Evaluacion: empresa autonoma inicial para usuarios existentes (#404)

Documento de analisis de la fase 1 de la issue #404. No modifica codigo de aplicacion, no incluye migracion Alembic y no ejecuta consultas sobre produccion (la medicion real queda reservada a un administrador).

---

## 1. Resumen y alcance de la fase

### Contexto
Desde la issue #200, el alta publica (`POST /api/v2/auth/register` en `backend/src/access/application/use_cases/auth/register_user.py` y Google OAuth en `backend/src/access/application/use_cases/auth/google_sign_in.py`) crea en una sola transaccion el usuario (`role = user`), una empresa autonoma `"Empresa de <Nombre> <Apellido>"` (`is_managed = false`, `tax_config = {}`, `settings = {}`), tres tipos de turno sin pluses (`por_horas`, `por_dias`, `fijo`) y su membresia `worker` activa (`R-ACC-75` a `R-ACC-77`).

Los usuarios previos a #200 o creados por el administrador de plataforma (`POST /api/v2/admin/users`, `CreateUserUseCase`) o por invitacion (`AcceptInvitationUseCase`) que ya operan en una o varias empresas gestionadas (`is_managed = true`) no tienen esa empresa autonoma inicial. Ademas, `R-EMP-15` ya contempla el script `backend/scripts/create_personal_companies.py`, que cubre unicamente a usuarios `role = user` sin ninguna fila en `company_members`.

Referencias principales:
- `docs/dominio/acceso.md`: `R-ACC-10`, `R-ACC-11`, `R-ACC-26`, `R-ACC-34`, `R-ACC-43`, `R-ACC-75` a `R-ACC-77`, `R-ACC-81`.
- `docs/dominio/empresa.md`: `R-EMP-15`.
- `docs/dominio/modulo.md`: `R-MOD-03`, `R-MOD-16`, `R-MOD-17`, `R-MOD-22` a `R-MOD-27`.
- `docs/dominio/auditoria.md`: `R-AUD-01`, `R-AUD-03`, `R-AUD-10`, `R-AUD-17`, `R-AUD-29`.
- `docs/preguntas-abiertas.md`: `O12` (cerrada) y `O16` (cobro B2C aplazado).
- `docs/producto/notificaciones-administrador.md`: evento `pa_user_registered` (#402).

### Interpretacion de la pregunta abierta (nota de voz)
Se interpreta "base de datos de prueba inicial" como la empresa autonoma inicial con sus tres tipos de turno sin pluses que se crea en el alta publica (`register_user.py`, `R-ACC-75` a `R-ACC-77`), y no como datos de demostracion o muestra (turnos y jornadas de ejemplo de `backend/scripts/seed_demo_data.py`), que quedan fuera de alcance salvo correccion expresa del propietario.

### Fuera de alcance
- Implementar el backfill, la accion del usuario o la accion del administrador de plataforma (se decide primero en #404 y, si procede, se abre issue aparte).
- Modificar el alta publica (`register_user.py`) o el alta con Google (`google_sign_in.py`).
- Datos de ejemplo o demostracion (`backend/scripts/seed_demo_data.py`).
- Cobro o contratacion de planes B2C (`O16`, #195).
- Crear empresa propia al administrador de plataforma (`R-ACC-26`).

---

## 2. Consulta SQL de solo lectura preparada para produccion

> **Aviso de seguridad y privacidad**: esta consulta solo debe ejecutarla un administrador en modo de solo lectura contra la base de datos de produccion. Un agente nunca debe ejecutarla ni lanzar `./scripts/sync_db.sh`. En el comentario de la issue #404 solo se pegan los recuentos agregados, nunca correos, nombres ni UUIDs.

Comando de referencia en solo lectura (desde el servidor o tunel de administracion con `psql`):

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c "SET default_transaction_read_only = on;" -f consulta.sql
```

Consulta SQL agregada (sin datos personales, usando `CTE` y `EXISTS` para evitar multiplicacion de filas por multiples membresias):

```sql
WITH user_flags AS (
  SELECT
    u.id,
    u.is_active AS user_active,
    EXISTS (
      SELECT 1
      FROM company_members cm
      WHERE cm.user_id = u.id
    ) AS has_any_membership_row,
    EXISTS (
      SELECT 1
      FROM company_members cm
      WHERE cm.user_id = u.id
        AND cm.is_active = TRUE
    ) AS has_active_membership_row,
    EXISTS (
      SELECT 1
      FROM company_members cm
      JOIN companies c ON c.id = cm.company_id
      WHERE cm.user_id = u.id
        AND cm.is_active = TRUE
        AND c.is_active = TRUE
    ) AS has_active_membership_in_active_company,
    EXISTS (
      SELECT 1
      FROM company_members cm
      JOIN companies c ON c.id = cm.company_id
      WHERE cm.user_id = u.id
        AND cm.role = 'worker'
        AND c.is_managed = FALSE
    ) AS has_any_worker_autonomous,
    EXISTS (
      SELECT 1
      FROM company_members cm
      JOIN companies c ON c.id = cm.company_id
      WHERE cm.user_id = u.id
        AND cm.is_active = TRUE
        AND cm.role = 'worker'
        AND c.is_active = TRUE
        AND c.is_managed = FALSE
    ) AS has_active_worker_autonomous,
    EXISTS (
      SELECT 1
      FROM company_members cm
      JOIN companies c ON c.id = cm.company_id
      WHERE cm.user_id = u.id
        AND cm.is_active = TRUE
        AND cm.role IN ('manager', 'admin')
        AND c.is_active = TRUE
    ) AS has_active_manager_role
  FROM users u
  WHERE u.role = 'user'
)
SELECT
  COUNT(*) AS total_usuarios_user,
  COUNT(*) FILTER (WHERE user_active) AS usuarios_user_activos,
  COUNT(*) FILTER (
    WHERE has_active_membership_row
      AND NOT has_any_worker_autonomous
  ) AS afectados_criterio_literal_404,
  COUNT(*) FILTER (
    WHERE user_active
      AND has_active_membership_in_active_company
      AND NOT has_active_worker_autonomous
  ) AS afectados_operativos_activos,
  COUNT(*) FILTER (
    WHERE user_active
      AND has_active_membership_in_active_company
      AND NOT has_active_worker_autonomous
      AND NOT has_active_manager_role
  ) AS afectados_operativos_solo_worker,
  COUNT(*) FILTER (
    WHERE user_active
      AND has_active_membership_in_active_company
      AND NOT has_active_worker_autonomous
      AND has_active_manager_role
  ) AS afectados_operativos_con_rol_manager,
  COUNT(*) FILTER (
    WHERE user_active
      AND has_active_worker_autonomous
  ) AS activos_ya_con_autonoma,
  COUNT(*) FILTER (
    WHERE user_active
      AND NOT has_any_membership_row
  ) AS activos_sin_ninguna_membresia,
  COUNT(*) FILTER (
    WHERE user_active
      AND has_any_membership_row
      AND NOT has_active_membership_in_active_company
  ) AS activos_solo_membresias_inactivas_o_suspendidas
FROM user_flags;
```

### Que mide cada columna
- `total_usuarios_user` / `usuarios_user_activos`: universo total de usuarios no PA (`users.role = 'user'`, excluye PA `role = 'admin'` por `R-ACC-26`).
- `afectados_criterio_literal_404`: criterio literal de la issue (usuarios `role = 'user'` con alguna membresia `is_active = true` y ninguna membresia `worker` en empresa `is_managed = false`), util como cota superior sin filtrar usuarios desactivados o empresas suspendidas.
- `afectados_operativos_activos`: subconjunto operativo real (`users.is_active = true`, membresia activa en empresa activa, sin membresia `worker` activa en empresa autonoma activa). Es el numero que debe guiar la decision de producto.
- `afectados_operativos_solo_worker` vs `afectados_operativos_con_rol_manager`: desglose de los afectados operativos segun si operan solo como `worker` o tambien tienen rol `manager` (o heredado `admin`) en alguna escuela activa.
- `activos_ya_con_autonoma`: usuarios activos que ya tienen empresa autonoma propia operativa.
- `activos_sin_ninguna_membresia`: usuarios activos sin filas en `company_members` (ya cubiertos por `backend/scripts/create_personal_companies.py`).
- `activos_solo_membresias_inactivas_o_suspendidas`: usuarios activos que tienen filas en `company_members` pero ninguna combinacion activa (`cm.is_active = true` y `c.is_active = true`); `create_personal_companies.py` los omite hoy porque filtra `~models.User.company_memberships.any()`.

---

## 3. Analisis de los 5 puntos de la propuesta

### Punto 1: Si merece la pena
Hoy hay pocos usuarios en la plataforma y casi todos operan vinculados a escuelas gestionadas creadas por el administrador de plataforma. Crear de oficio una empresa autonoma para usuarios que no la han pedido y que trabajan exclusivamente con su escuela aporta poco valor practico y anade ruido (en el selector de empresa del usuario y en el informe de uso del PA).

La decision definitiva depende del recuento de produccion (`afectados_operativos_activos`) y de si existe demanda real de trabajadores que quieran registrar turnos particulares fuera de su escuela:
- Si el recuento es bajo y ningun usuario la solicita, no compensa hacer backfill masivo (cierre como `wontfix`).
- Si algun usuario concreto la necesita, basta una accion puntual o bajo demanda, sin tocar al resto de usuarios existentes.

### Punto 2: A quien aplicaria
Comparativa de los tres universos posibles (siempre excluyendo a `users.role = 'admin'` por `R-ACC-26` y a usuarios con `users.is_active = false` por `R-ACC-10`):

1. **Todos los usuarios existentes sin empresa autonoma**:
   - Pros: homogeneiza a toda la base de usuarios con el alta publica (`R-ACC-75`).
   - Contras: genera empresas vacias ("fantasma") para usuarios que solo fichan en su escuela gestionada, ensucia `GET /api/v2/admin/usage-report` y hace aparecer una segunda empresa inesperada en "Cambiar Contexto".
2. **Solo usuarios sin ninguna membresia**:
   - Ya cubierto parcialmente por `backend/scripts/create_personal_companies.py` (`~models.User.company_memberships.any()`).
   - Matiz detectado en codigo: `create_personal_companies.py` usa un solo tipo de turno (`"particular": "Particular"`) y `settings={"default_is_gross": False}`, mientras que `R-ACC-76` (`default_public_worklog_definitions`) crea tres tipos (`por_horas`, `por_dias`, `fijo`) y `settings={}`. Ademas, omite a usuarios con todas sus membresias inactivas o en empresas suspendidas.
   - No resuelve el caso de #404 (usuarios con membresia activa en empresa gestionada).
3. **Solo los usuarios que la pidan (bajo demanda)**:
   - Pros: cero empresas vacias no deseadas, cero sorpresa en el selector de empresa de usuarios existentes, cumple la expectativa solo para quien realmente quiere llevar turnos autonomos.
   - Contras: requiere un pequeno endpoint/UI (si es self-service) o una accion del PA sobre ese usuario concreto.

### Punto 3: Como hacerlo (comparativa de opciones)

#### Hallazgo tecnico previo sobre `create_autonomous_account`
En `backend/src/access/application/use_cases/auth/register_user.py`, `create_autonomous_account` crea **primero el usuario** (`await user_repo.add(..., commit=False)`), captura `ConflictException` devolviendo `None` si el correo ya existe, y despues registra `AuditAction.USER_REGISTERED`. Por tanto, **no puede invocarse directamente sobre usuarios ya existentes**.

Si se implementa cualquiera de las tres opciones en una issue posterior, hay que extraer de `register_user.py` un helper compartido (por ejemplo `create_autonomous_company_for_user`) que:
- Reutilice `build_autonomous_company_name` (con fallback a la parte local del correo o `"Empresa propia"` si `first_name`/`last_name` son nulos, como ya hace `create_personal_companies.py`, dado que `CreateUserUseCase` admite nombres nulos) y `default_public_worklog_definitions()` (`por_horas`, `por_dias`, `fijo`).
- Cree `Company(is_managed=False, is_active=True, tax_config={}, settings={}, platform_settings={})` y `CompanyMember(role=CompanyRole.WORKER, is_active=True, sort_order=DEFAULT_MEMBER_SORT_ORDER, is_gross=False, rates_config={}, settings={})`.

#### Tabla comparativa

| Criterio | Opcion A: Script de backfill | Opcion B: Accion bajo demanda del usuario | Opcion C: Accion del PA sobre un usuario |
|---|---|---|---|
| Quien la ejecuta | Administrador por CLI en servidor | El propio usuario desde la app | El PA desde panel/API admin (o script con `--user-id`) |
| Alcance sobre usuarios | Masivo (todos los afectados) o filtrado | Solo quien la pulsa | Solo el usuario que la solicita |
| Riesgo de empresas fantasma | Alto (en modo masivo) | Nulo | Nulo |
| Complejidad tecnica | Baja (`backend/scripts/`, patron `repair_common.py`) | Media (caso de uso + endpoint + boton en UI + tests) | Baja-media (endpoint en `backend/routers/v2/admin/users.py` o CLI dirigido) |
| Idempotencia y guardias | `--dry-run` por defecto, `--apply`, `--backup-dir`, omite PA y ya cubiertos | Rechaza si es PA, si esta en suplantacion (`R-ACC-66`) o si ya tiene empresa `is_managed=false` como `worker` | Rechaza si el objetivo es PA (`R-ACC-26`), inactivo o ya tiene autonoma |
| Refresco de sesion / `cid` | Se ve en el siguiente login o en `GET /me/companies` | Debe evitar sorprender; opcionalmente `switch-scope` o mostrar enlace en selector | Se ve en el siguiente login o en `GET /me/companies` |

### Punto 4: Auditoria (`docs/dominio/auditoria.md` y `backend/audit.py`)
- **No reutilizar `AuditAction.USER_REGISTERED` (`user.registered`)**:
  1. `R-AUD-29` define `user.registered` especificamente para el alta publica de un usuario nuevo junto con su empresa autonoma.
  2. El diseno aprobado en #402 (`docs/producto/notificaciones-administrador.md`) dispara la notificacion `pa_user_registered` desde `create_autonomous_account` donde se audita `USER_REGISTERED`. Reutilizarla para usuarios existentes distorsionaria las metricas de altas nuevas y emitiria falsos avisos al PA.
- **Mecanismo recomendado**:
  - Registrar en la misma transaccion (`R-AUD-01`) los eventos ya vigentes en `AuditAction` y `KNOWN_ACTIONS`:
    - `AuditAction.COMPANY_CREATED` (`company.created`, `R-AUD-10`)
    - `AuditAction.MEMBER_ADDED` (`member.added`, `R-AUD-17`)
  - Es un patron parecido al de `backend/scripts/create_personal_companies.py` (que marca la auditoria con `extra={"script": TOPIC}`; la clave `source` solo existe en `create_autonomous_account`), incluyendo `extra={"source": ...}` (por ejemplo `"backfill_autonomous_company"`, `"self_service_autonomous_company"` o `"admin_autonomous_company"`), `actor_id` segun el caso (`None` en script de sistema, `user.id` en self-service por `R-AUD-03`, `admin.id` en accion del PA) y `target_user_id=user.id`.
  - En caso de implementar la Opcion B y requerir un filtro unico en `/admin/audit-logs`, se podria anadir una `AuditAction` especifica (por ejemplo `company.autonomous_created`), nunca `user.registered`.

### Punto 5: Efectos sobre limites de plan, modulos y selector de empresa

#### Limites de plan (`backend/src/membership/application/use_cases/plan_limits.py`, `R-MOD-22` a `R-MOD-27`)
- **Sin impacto en las escuelas gestionadas existentes**: `evaluate_member_addition` y `company_monthly_usage` calculan recuentos y picos por `company_id`. Anadir al usuario una empresa autonoma nueva no altera el pico ni la facturacion de las escuelas donde ya es miembro.
- **En la propia empresa autonoma**: nace con `platform_settings = {}` (`plan = None`, `plan_kind = "none"` en `usage_common.py`), sin limites personalizados (`max_monitors = None`, `max_managers = None`) y sin manager (`role = worker`, `R-ACC-77`).
- **Impacto operativo en el informe del PA**: `GetUsageReportUseCase` (`GET /api/v2/admin/usage-report`) pagina y lista **todas** las empresas de la tabla `companies`. Cada empresa autonoma creada aparecera como una fila adicional con `plan_kind = "none"`, `peak_monitors = 1` y `peak_managers = 0`. Un backfill masivo multiplica el ruido en ese informe si los usuarios no la usan.

#### Modulos (`docs/dominio/modulo.md`, `R-MOD-03`, `R-MOD-16`, `R-MOD-17`)
- Aislamiento total por empresa activa (`cid`): los modulos de pago (`worker_daily_report`, `reports`) de una escuela gestionada no se heredan ni se filtran a la empresa autonoma, y viceversa (`R-MOD-16`).
- La empresa autonoma nace sin modulos de pago (`R-ACC-06`).
- Nota tecnica observada: `CreateCompanyUseCase` invoca `DefaultModuleSubscriberPort.subscribe_company` (que suscribe `push_notifications` si existe activo en catalogo), mientras que `register_user.py` y `create_personal_companies.py` no lo invocan; un futuro helper compartido puede decidir si mantener la paridad exacta con `register_user.py` (sin suscripcion automatica) o anadir `push_notifications` segun criterio de #98.

#### Selector de empresa y empresa activa (`resolve_active_company`, `ListMyCompaniesUseCase`, `ScopeSelectionDialog`)
- **Login siguiente (`backend/auth.py:resolve_active_company`, `R-ACC-34`, `R-ACC-43`)**:
  - Si el navegador envia `localStorage.lastCompanyId` (`R-ACC-43`) y sigue siendo una membresia activa de una empresa activa, se mantiene esa escuela.
  - Sin `company_id` sugerido, `resolve_active_company` ordena por `CompanyMember.sort_order ASC, CompanyMember.joined_at ASC`. Como la membresia nueva nace con `sort_order = 1000` (`DEFAULT_MEMBER_SORT_ORDER`) y `joined_at` actual, queda detras de las escuelas existentes (salvo el caso marginal de que una escuela previa hubiese sido reordenada con `sort_order > 1000`).
- **Listado y UI (`GET /api/v2/me/companies`, `ScopeSelectionDialog`, `Sidebar`, `MoreSheet`)**:
  - La nueva empresa autonoma aparecera en "Cambiar Contexto" (`ScopeSelectionDialog`) como `"Empresa de <Nombre> <Apellido>"` con rol `worker`.
  - Nota tecnica observada: `SqlAlchemyCompanyMemberRepository.list_companies_by_user_sync` (usado por `ListMyCompaniesUseCase`) no aplica `order_by`, por lo que el orden visual en `ScopeSelectionDialog` no esta garantizado frente a `resolve_active_company`.
  - Para un usuario que solo trabaja en una escuela gestionada, pasar de 1 empresa a 2 empresas de forma automatica aumenta el riesgo de cambiar de contexto por error y ver un calendario vacio, lo que refuerza evitar un backfill masivo no solicitado.

---

## 4. Decision recomendada y arbol de cierre

A la espera de que un administrador ejecute la consulta SQL de la seccion 2 en produccion y publique los recuentos en #404:

1. **Recomendacion general**: **no ejecutar backfill masivo** (Opcion A descartada por defecto para usuarios con membresias activas, por generar empresas fantasma, ruido en `usage-report` y confusion en el selector de contexto).
2. **Rama 1 (escenario esperado: pocos afectados operativos y sin demanda activa)**:
   - Cerrar #404 con la label `wontfix` indicando los recuentos observados y el motivo.
   - Precisar `R-EMP-15` en `docs/dominio/empresa.md` para dejar claro que el script historico cubre solo a usuarios sin membresias, y que los usuarios ya vinculados a empresas gestionadas no reciben empresa autonoma retroactiva de oficio.
3. **Rama 2 (si existen casos puntuales que la pidan, pero volumen bajo)**:
   - Implementar la **Opcion C** (accion puntual del PA sobre un usuario concreto o script dirigido con `--user-id`) en una issue nueva de implementacion, reutilizando el helper compartido sin `USER_REGISTERED`.
4. **Rama 3 (si el recuento es significativo o se preve demanda recurrente de usuarios creados por PA o invitacion)**:
   - Implementar la **Opcion B** (accion bajo demanda del propio usuario: `POST /api/v2/me/autonomous-company`, disponible solo si `role = user` y no tiene ya empresa autonoma como `worker`, bloqueada en suplantacion) en una issue nueva de implementacion.

---

## 5. Propuesta de texto para reglas de dominio

- `docs/dominio/acceso.md`: no requiere cambios (`R-ACC-11`, `R-ACC-26` y `R-ACC-75` a `R-ACC-77` siguen vigentes tal cual).
- `docs/dominio/empresa.md` (`R-EMP-15`, actualmente en estado `Cerrado`): no se edita en este PR hasta que el responsable confirme la decision tras el recuento (`docs/dominio/README.md`). Propuestas exactas segun la rama elegida:

**Si se cierra como `wontfix` (Rama 1)**:
> `R-EMP-15`: Todo turno pertenece a una empresa. Los usuarios creados por alta publica reciben su empresa autonoma inicial al registrarse (R-ACC-75 a R-ACC-77); los usuarios existentes sin ninguna membresia la reciben una vez mediante `backend/scripts/create_personal_companies.py`. Los usuarios existentes ya vinculados a empresas gestionadas no reciben empresa autonoma retroactiva de oficio (#404).

**Si se aprueba accion bajo demanda (Rama 2 u Opcion B de Rama 3)**:
> `R-EMP-15`: Todo turno pertenece a una empresa. Los usuarios creados por alta publica reciben su empresa autonoma inicial al registrarse (R-ACC-75 a R-ACC-77); los usuarios existentes sin ninguna membresia la reciben una vez mediante `backend/scripts/create_personal_companies.py`, y los usuarios `role = user` vinculados solo a empresas gestionadas pueden obtener su empresa autonoma propia bajo demanda (sin backfill masivo de oficio, #404).

---

## 6. Borrador de comentario de cierre para la issue #404

Copiar, sustituir los recuentos `<...>` tras ejecutar la consulta SQL de produccion y marcar la rama elegida:

```markdown
### Recuento en produccion (consulta de solo lectura, sin datos personales)

- Total usuarios `role = user`: `<N>` (activos: `<N>`)
- Afectados criterio literal #404 (membresia activa y sin autonoma como `worker`): `<N>`
- Afectados operativos activos (`users.is_active = true`, membresia activa en empresa activa, sin autonoma activa): `<N>` (solo `worker`: `<N>`, con rol `manager`/`admin`: `<N>`)
- Activos que ya tienen autonoma: `<N>`
- Activos sin ninguna membresia (`create_personal_companies.py`): `<N>`
- Activos solo con membresias inactivas o empresas suspendidas: `<N>`

### Decision documentada (analisis completo en `docs/producto/evaluacion-empresa-autonoma-usuarios-existentes.md`)

1. **Si se hace o no**: [No se hace backfill masivo (cerrar como `wontfix`) / Se implementa bajo demanda en issue aparte #<id>].
2. **A quien aplica**: excluye siempre al administrador de plataforma (`R-ACC-26`) y cuentas desactivadas (`R-ACC-10`). Los usuarios sin ninguna membresia ya estan cubiertos por `backend/scripts/create_personal_companies.py`. Para usuarios ya activos en escuelas gestionadas se descarta el backfill masivo por generar empresas vacias, ruido en `/api/v2/admin/usage-report` y confusion en el selector de contexto; en caso de habilitarse, aplica solo bajo demanda.
3. **Comparativa de opciones**:
   - **Script de backfill**: sencillo (`repair_common.py`, `--dry-run`/`--apply`), pero invasivo en modo masivo; valido solo en modo dirigido (`--user-id`). Nota tecnica: `create_autonomous_account` en `register_user.py` inserta primero el `User` y registra `USER_REGISTERED`, por lo que no es reutilizable directamente y requeriria extraer un helper compartido `create_autonomous_company_for_user` con `build_autonomous_company_name` y `default_public_worklog_definitions`.
   - **Accion bajo demanda del usuario**: evita empresas fantasma y escala sin intervencion del PA; exige endpoint y boton en perfil/selector, bloqueado para PA y en suplantacion (`R-ACC-66`).
   - **Accion del PA sobre un usuario concreto**: minima superficie de cambio y sin ruido si la demanda es excepcional.
4. **Auditoria**: no reutilizar `AuditAction.USER_REGISTERED` (`R-AUD-29` es para alta publica y dispararia falsos avisos `pa_user_registered` de #402). Registrar `company.created` (`R-AUD-10`) y `member.added` (`R-AUD-17`) en la misma transaccion (`R-AUD-01`) con `extra={"source": ...}` (clave de `create_autonomous_account`; `create_personal_companies.py` usa `extra={"script": ...}`), o una accion especifica `company.autonomous_created` si se implementa self-service.
5. **Limites de plan, modulos y selector**:
   - **Limites (`plan_limits.py`)**: cero impacto en las escuelas gestionadas (los picos son por `company_id`). La autonoma nace sin plan (`plan = None`, `plan_kind = "none"`), pero aparece en `GET /api/v2/admin/usage-report`.
   - **Modulos**: aislamiento total por `cid`; nace sin modulos de pago (`R-ACC-06`, `R-MOD-16`).
   - **Selector y empresa activa**: `resolve_active_company` respeta `lastCompanyId` (`R-ACC-43`) y ordena por `sort_order ASC, joined_at ASC`, por lo que con `sort_order = 1000` la nueva empresa queda detras de las escuelas existentes en el login, aunque si aparece en `ScopeSelectionDialog` (`GET /api/v2/me/companies`, cuya consulta actual en `list_companies_by_user_sync` no tiene `order_by`).

### Propuesta de texto para `docs/dominio/empresa.md` (`R-EMP-15`)

> [Pegar la redaccion elegida de la seccion 5 del documento de evaluacion]
```

---

## 7. Borrador de issue de implementacion (solo si tras el recuento se decide hacerlo)

Usar este esquema con `/issue-create` unicamente si se aprueba la Rama 2 (Opcion C) o Rama 3 (Opcion B):

- **Titulo sugerido**: `feat(acceso): permitir crear empresa autonoma bajo demanda a usuarios existentes`
- **Alcance tecnico**:
  - Extraer helper compartido en `backend/src/access/application/use_cases/auth/register_user.py` (o modulo comun de `access`) para crear la empresa autonoma de un usuario existente reutilizando `build_autonomous_company_name` (con fallback a correo/nombre por defecto si `first_name`/`last_name` son nulos) y `default_public_worklog_definitions()`.
  - Excluir `users.role = 'admin'` (`R-ACC-26`), usuarios inactivos (`R-ACC-10`), suplantacion (`R-ACC-66`, en caso self-service) y usuarios que ya tengan una membresia `worker` en una empresa con `is_managed = false`.
  - Auditar en la misma transaccion (`R-AUD-01`) con `company.created` y `member.added` + `extra={"source": ...}` (prohibido emitir `user.registered`).
  - **Sin migracion Alembic**.
- **Criterios de aceptacion verificables**:
  - El usuario elegible recibe exactamente una empresa `is_managed = false`, `is_active = true`, `tax_config = {}`, `settings = {}`, `platform_settings = {}` y los 3 tipos de turno (`por_horas`, `por_dias`, `fijo`), con membresia `worker` activa (`sort_order = 1000`).
  - La segunda peticion para el mismo usuario es rechazada o idempotente sin crear duplicados.
  - Un PA recibe 403/422; en suplantacion responde 403 (`R-ACC-66`).
  - `audit_logs` registra `company.created` y `member.added` y no registra `user.registered`.
  - Tests unitarios y de integracion en `backend/tests/` pasando en verde, mas `R-EMP-15` actualizada en `docs/dominio/empresa.md` y linea en `CHANGELOG.md`.
