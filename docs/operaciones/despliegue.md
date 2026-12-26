# Despliegue de produccion

Produccion corre siempre una version fija y conocida. `deploy-prod` ya no despliega por webhook: publica las imagenes y el tag git, y el despliegue y el rollback se hacen cambiando `IMAGE_TAG` en el stack de produccion de Komodo. En dev no cambia nada: cada merge a `develop` despliega `X.Y.Z-dev.N` (ADR-0001).

## Como funciona

- `docker-compose.prod.yml` exige `IMAGE_TAG` en `migrate`, `backend`, `frontend` y `gateway`. Sin la variable, el stack no arranca y el error indica que falta (`required variable IMAGE_TAG is missing a value`). No existe valor por defecto ni se usa `latest`.
- `IMAGE_TAG` es una version con prefijo `v`, por ejemplo `v0.28.0`. Se define en las variables del stack de produccion en Komodo, no en el repositorio.
- `DEPLOY_ENV` (`prod` o `dev`) tambien es obligatoria en `migrate` y decide donde va el backup previo. Se define una vez en las variables de cada stack de Komodo; no se deduce de `BACKUP_DIR`. En el stack de produccion, ademas, `BACKUP_DIR` debe estar definida y el usuario del contenedor del backend (`saas_user`) debe poder escribir en `${BACKUP_DIR}/pre-migrate`.
- `deploy-prod.yml` se ejecuta con cada push a `main` (y `workflow_dispatch`): construye y publica `backend`, `frontend` y `gateway` con los tags `vX.Y.Z` y `latest`, y crea el tag git `vX.Y.Z` si no existe. `latest` se sigue publicando por compatibilidad, pero produccion no debe usarlo.

## Desplegar una version

1. Haz la release (skill `release`): el PR de `develop` a `main` lo fusiona el usuario.
2. Espera a que `deploy-prod` termine en verde y comprueba que existen las imagenes y el tag:

   ```bash
   gh run list --repo hugovelez16/saas-ski-portal --workflow deploy-prod.yml --limit 1
   git ls-remote --tags origin 'refs/tags/vX.Y.Z'
   ```

3. Antes de desplegar, si la version lleva una migracion con paso previo (script de reparacion), sigue la seccion "Migraciones con paso previo" de este documento. El backup previo lo hace `migrate` solo.
4. En Komodo, abre el stack de produccion y cambia `IMAGE_TAG` a `vX.Y.Z`.
5. Despliega el stack (Deploy). El servicio `migrate` aplica las migraciones y `backend` arranca cuando termina bien.
6. Verifica:
   - Logs del gateway: cada linea debe mostrar la IP real del cliente y `realip_from=<IP del proxy de confianza>` (ver `gateway-ip-real.md`). Si `realip_from` sale vacio o con la IP del cliente, revisa `TRUSTED_PROXIES`.
   - Salud: la ruta `/health` del gateway responde 200 (`curl -fsS https://<dominio>/health`). Incluye `push_loop.last_heartbeat` y `push_loop.on_time` para una sonda externa (`on_time` solo indica que el bucle sigue vivo, no que los avisos se envien sin errores); siempre responde 200, el healthcheck de Docker y Komodo no cambian.
   - Los contenedores `migrate` (terminado con exito), `backend`, `frontend` y `gateway` estan en la version esperada.

## Rollback

1. En Komodo, pon `IMAGE_TAG` a la version anterior (por ejemplo `v0.27.0`) y redespliega. Las imagenes anteriores siguen en GHCR; no se borran.
2. Si la version nueva aplico una migracion, decide antes de cambiar la imagen:
   - Si el `downgrade` es completo: ejecuta `alembic downgrade -1` con la imagen NUEVA (es la que contiene los ficheros de migracion) y despues cambia `IMAGE_TAG`. El orden importa.
   - Si el `downgrade` no es completo: restaura el backup previo (`backups.md`) y despues cambia `IMAGE_TAG`.
   El detalle operativo esta en la seccion "Migraciones con paso previo" y la decision en `docs/decisiones/ADR-0010-migraciones-con-paso-previo.md`.
3. Verifica igual que tras un despliegue.

## Migraciones con paso previo

Aplica a toda version con migracion Alembic que altere o borre columnas o pueda chocar con datos existentes (ADR-0010). Todo comando de produccion lo ejecuta el usuario, nunca un agente.

1. **Backup previo (automatico)**: ya no se hace a mano. El servicio `migrate` ejecuta `backend/scripts/migrate_con_backup.sh`: si hay migraciones pendientes (`alembic current` distinto de `alembic heads`), hace un `pg_dump -Fc`, lo comprueba con `pg_restore --list` y solo entonces ejecuta `alembic upgrade head`. Si el volcado o su comprobacion fallan, `migrate` falla y `backend` no arranca. Solo anota el `IMAGE_TAG` actual para rollback. Ventana aceptada: el contenedor `backend` anterior sigue sirviendo entre el volcado y la migracion, asi que restaurar ese volcado pierde las escrituras de esos segundos. Detalle del fichero y de la retencion en `backups.md` (seccion 5).
2. **Inventario de vistas manuales (solo lectura)**: si la migracion altera o borra columnas, revisa las vistas del esquema `public` (`pg_views`) y sus dependencias sobre las columnas afectadas (`pg_depend` y `pg_rewrite`), porque bloquean `ALTER`/`DROP`. Las migraciones que usan `backend/migration_helpers.py` guardan y restauran propietario, definicion y privilegios (`GRANT`) al recrear vistas; si aparece una vista no prevista, adaptarla es decision manual antes de migrar.
3. **Ensayo previo con copia anonimizada (recomendado)**: levanta un Postgres 16 desechable en `127.0.0.1` sin volumenes, restaura el volcado, anonimiza antes de cualquier consulta los datos personales (`users`: `email`, `hashed_password`, `first_name`, `last_name`, `otp_secret`; `user_sessions`: `refresh_token`, `ip_address`, `device_name`) y ensaya `alembic upgrade head`, el script en `--dry-run` y la migracion. Al terminar, destruye el contenedor y el volcado temporal.
4. **Script de reparacion de datos (`backend/scripts/`)**:
   - Se ejecuta desde la imagen publicada del backend (`python3 -m scripts.<nombre>`) montando `${BACKUP_DIR}:/backups:z` para guardar los ficheros JSON fuera del repo (permisos `0600`, sin secretos).
   - `--dry-run` es el modo por defecto (no escribe). `--apply --backup-dir /backups/repairs` aplica los cambios en una unica transaccion tras escribir el backup.
   - Codigos de salida: `0` limpio, `2` pendientes de decision manual (no se tocan automaticamente), `1` error.
   - Repite `--dry-run` tras resolver los pendientes manuales y aplicar `--apply` hasta obtener codigo `0`, y vuelve a comprobarlo justo antes de desplegar.
   - Excepcion (ADR-0010, actualizacion 2026-11-29): si la regla de reparacion esta cerrada y es determinista, la migracion repara ella misma con auditoria y el script queda opcional en `--dry-run` para revisar antes. Caso actual: `b7e1a0d10016_member_is_gross` (R-TAR-07).
5. **Si `migrate` falla**: PostgreSQL revierte la transaccion DDL y `backend` no arranca (`service_completed_successfully`). Lee el log de `migrate` (en las migraciones que abortan, indica el script a ejecutar), corrige los datos y relanza el despliegue.
6. **Si falla tras aplicar la migracion**:
   - Con `downgrade` completo: ejecuta `docker compose -f docker-compose.prod.yml run --rm migrate python3 -m alembic downgrade -1` con la imagen NUEVA y despues cambia `IMAGE_TAG` a la version anterior.
   - Con `downgrade` incompleto (perdida de datos): para `backend` y `frontend`, restaura el backup del paso 1 (`backups.md`), cambia `IMAGE_TAG` a la version anterior y redespliega. Los ficheros de `${BACKUP_DIR}/repairs/` permiten recuperacion parcial si procede.

## Pipeline CI/CD

Los workflows de GitHub Actions viven en `.github/workflows/`:

- **Validacion en PR (`ci.yml`)**: se ejecuta en pull requests hacia `develop` y `main` (o bajo `workflow_dispatch`). Un trabajo previo (`changes`, con `dorny/paths-filter`) detecta que partes cambian para omitir trabajos sin cambios (salvo ejecucion manual) y reutiliza marcas en cache para codigo ya validado:
  - `backend-qa`: Python 3.12, `ruff check backend/`, `alembic upgrade head` y `pytest` (en paralelo y despues en serie los tests con DDL) frente a PostgreSQL 16 y Redis 7.
  - `frontend-qa`: Node 20, `node --test tests/hooks/*.test.mjs`, `npm run lint`, `npx tsc --noEmit`, `npm test` y `npm run build`.
- **Despliegue de desarrollo (`deploy-dev.yml`)**: al fusionar en `develop`, empaqueta la documentacion del asistente (`./scripts/empaquetar_conocimiento.sh`), compila y publica en GHCR las imagenes `backend`, `frontend` y `gateway` con los tags `dev-vX.Y.Z-dev.N` y `dev-latest`, dispara el webhook firmado de despliegue de desarrollo en Komodo y crea el tag git `vX.Y.Z-dev.N`.
- **Publicacion de produccion (`deploy-prod.yml`)**: al fusionar en `main`, empaqueta la documentacion del asistente, compila y publica en GHCR las imagenes con los tags `vX.Y.Z` y `latest` y crea el tag git `vX.Y.Z`. No despliega automaticamente: el despliegue se hace cambiando `IMAGE_TAG` en el stack de produccion de Komodo, donde el servicio `migrate` realiza un backup previo (`pg_dump -Fc`) y aplica `alembic upgrade head` antes de arrancar `backend`.

```mermaid
sequenceDiagram
    participant Dev as Desarrollador
    participant GH as GitHub Actions
    participant GHCR as GHCR
    participant Komodo as Komodo
    participant Migrate as Servicio migrate
    participant Stack as Servicios prod

    Dev->>GH: Merge a main
    GH->>GH: Empaqueta docs del asistente
    GH->>GHCR: Publica imagenes vX.Y.Z y latest
    GH->>GH: Crea tag git vX.Y.Z
    Dev->>Komodo: Fija IMAGE_TAG=vX.Y.Z y pulsa Deploy
    Komodo->>GHCR: Descarga imagenes vX.Y.Z
    Komodo->>Migrate: Ejecuta backup previo y alembic upgrade head
    Migrate-->>Stack: Completa con exito y arranca backend, frontend y gateway
```

## Acceso publico y tunel SSH

En produccion la aplicacion se sirve en `https://clases.vesotel.com` sin exponer directamente los puertos internos del servidor privado a Internet:

```mermaid
graph LR
    User["Usuarios (Internet)"] -->|"HTTPS clases.vesotel.com"| VPS["VPS publico (Nginx + TLS)"]
    VPS <-->|"Tunel SSH reverso"| NPM["Nginx Proxy Manager (LXC Proxmox)"]
    NPM -->|"Red privada"| Gateway["Gateway Nginx (stack Compose)"]
    Gateway -->|"/api/"| Backend["Backend FastAPI"]
    Gateway -->|"/"| Frontend["Frontend Next.js"]
```

1. **VPS publico (Nginx)**: termina TLS con Let's Encrypt para `clases.vesotel.com`, anade la IP del cliente a `X-Forwarded-For` y reenvia el trafico hacia el tunel SSH reverso.
2. **Tunel SSH reverso y Nginx Proxy Manager**: conecta el VPS con un LXC de Proxmox en la red privada, que conserva `X-Forwarded-For` y reenvia al puerto publicado del contenedor `gateway`.
3. **Gateway Nginx del stack**: obtiene la IP real del cliente descartando los saltos definidos en `TRUSTED_PROXIES`, aplica los limites de tasa (`limit_req`) y enruta `/api/` al backend y `/` al frontend. El detalle de cabeceras, zonas y verificacion esta en [gateway-ip-real.md](gateway-ip-real.md).

### Buffers de cabeceras en los proxies

Los proxies situados delante del gateway necesitan buffers de cabeceras mayores que los de por defecto (`proxy_buffer_size` de 4k u 8k). La suplantacion de usuario (`POST /api/v2/admin/impersonate/<id>`) devuelve cinco `Set-Cookie`, cuatro de ellos con JWT RS256, y la respuesta no cabe en ellos.

- **Sintoma**: el navegador recibe `502` al suplantar y el gateway registra la misma peticion con `200`.
- **Causa**: el proxy rechaza las cabeceras de la respuesta y escribe en su log de error `upstream sent too big header while reading response header from upstream`.
- **Configuracion requerida**:

  ```nginx
  proxy_buffer_size 16k;
  proxy_buffers 4 16k;
  proxy_busy_buffers_size 32k;
  ```

- **Donde se aplica** (a mano, fuera del repositorio):
  - Nginx Proxy Manager: configuracion avanzada del proxy host de cada entorno (`clases.vesotel.com` en produccion, `clases.home.internal` en dev).
  - Nginx del VPS publico: en el sitio de `clases.vesotel.com`.
- **Verificacion**: entra como administrador de plataforma y suplanta un usuario desde `/admin/users`; debe cargar el dashboard. Si falla, revisa `proxy-host-<n>_error.log` en Nginx Proxy Manager y el log de error del Nginx del VPS.

## Ver las versiones publicadas

- Tags git: `git ls-remote --tags origin 'refs/tags/v*'` o la lista de tags del repositorio en GitHub. Los de produccion son `vX.Y.Z`; los de dev, `vX.Y.Z-dev.N`.
- Imagenes en GHCR: en GitHub, `Packages` del repositorio (`backend`, `frontend`, `gateway`). Los tags de produccion son `vX.Y.Z` y `latest`; los de dev, `dev-vX.Y.Z-dev.N` y `dev-latest`.
- Version desplegada hoy: el valor actual de `IMAGE_TAG` en el stack de produccion de Komodo.
