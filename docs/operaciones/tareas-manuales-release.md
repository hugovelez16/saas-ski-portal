# Tareas manuales de release (fuera del repositorio)

Lista viva de lo que NO se despliega con el codigo y hay que hacer a mano antes o despues de llevar los PRs del plan de empresa a `develop`, `main` y produccion. Cada bloque que anada una tarea de este tipo la apunta aqui en el mismo PR. Las acciones sobre produccion de los bloques con migracion (backup y script de reparacion con `--apply`) estan detalladas en la seccion "Migraciones con paso previo" de `despliegue.md`; aqui solo se enlazan.

Al terminar un despliegue, marcar la casilla con la fecha.

## Variables y secretos

| Variable | Donde se define | Bloque | Obligatoria | Efecto si falta |
|---|---|---|---|---|
| `NEXT_PUBLIC_CONTACT_EMAIL` | Variable (no secreto) de GitHub Actions del repositorio (Settings > Secrets and variables > Actions > Variables); la usan `deploy-dev.yml` y `deploy-prod.yml` como `build-arg` del frontend. No va en Komodo: se incrusta en el build, que ocurre en GitHub. Para desarrollo local, `.env`/entorno del contenedor de frontend. | PR-19 | No, pero conviene | El correo del administrador no se muestra en la pantalla "No estas vinculado a ninguna empresa" ni en el dialogo "Request Access" del login. No hay valor por defecto en el codigo. |
| `PRIVATE_KEY` y `PUBLIC_KEY` | `.env` del servidor de cada entorno (dev y produccion), en Komodo. Par RSA en formato PEM; los saltos de linea pueden ir escapados como `\n`. Si la clave privada va cifrada, tambien `JWT_PRIVATE_KEY_PASSPHRASE`. | #170 | Si (paso previo al despliegue) | El backend no arranca (`RuntimeError` al importar `auth`). Antes generaba un par distinto por worker y provocaba 401 intermitentes. |
| `ASSISTANT_PROVIDER` y `CLAUDE_CODE_OAUTH_TOKEN` | Variables del stack de cada entorno en Komodo (el token como secreto). Generacion y limites en `asistente.md`. | #255 | No | `POST /api/v2/assistant/ask` responde 503; el resto de la aplicacion funciona. |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` y `GOOGLE_OAUTH_REDIRECT_URI` | `.env` del servidor de cada entorno (dev y produccion), en Komodo. Cliente OAuth de Vesotel; la URL de retorno es `https://<host del portal>/api/v2/auth/google/callback` de cada entorno. | #202 | No, pero sin ellas no hay alta ni acceso con Google | Los endpoints `/api/v2/auth/google/start` y `/callback` responden 503 ("El acceso con Google no esta configurado"); el registro con correo y contrasena sigue funcionando. |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_SUBJECT` | `.env` del servidor de cada entorno (dev y produccion), en Komodo. Claves VAPID generadas una vez con `scripts/generate_vapid_keys.py`; la privada no se imprime ni se registra. Rotarlas invalida las suscripciones existentes. | Notificaciones push | No, pero sin ellas no hay push | `GET /api/v2/push/vapid-public-key` responde 503 ("Notificaciones push no configuradas"). Los envios fallan con "Web Push no configurado" y no llega ninguna notificacion; el resto de la aplicacion funciona. |
| `SUPPORT_EMAIL` | `.env` del servidor de cada entorno (dev y produccion), en Komodo. Buzon compartido adicional para los reportes de soporte. | Reportes de soporte | No. Los PA activos con `email_support_reports` reciben el correo aunque no este | El reporte se guarda igualmente con estado `nuevo`. Sin PA con correo de soporte activo ni `SUPPORT_EMAIL`, el correo no se envia y solo queda registrado en log. |

Notas:
- Las variables `NEXT_PUBLIC_*` de Next.js se incrustan en el build: cambiar el secreto exige volver a construir y publicar la imagen del frontend (merge a `develop` o `main`), no basta con reiniciar el contenedor.
- Una variable de GitHub no definida se pasa como cadena vacia: el build no falla.
- Si dev y produccion deben mostrar correos distintos, definir la variable por entorno de GitHub (Environments) en vez de a nivel de repositorio.

## Checklist por entorno

### develop (dev)
- [ ] Antes de desplegar #170: comprobar que el `.env` del servidor dev define `PRIVATE_KEY` y `PUBLIC_KEY` (par RSA PEM, sin imprimirlos; por ejemplo `grep -c '^PRIVATE_KEY=' .env` y `grep -c '^PUBLIC_KEY=' .env` deben dar 1). Sin ellas el backend no arrancara. `ALLOW_EPHEMERAL_JWT_KEYS` no debe estar activado.
- [ ] Crear la variable `NEXT_PUBLIC_CONTACT_EMAIL` en GitHub (Settings > Secrets and variables > Actions > Variables) antes del merge de PR-19 a `develop`.
- [ ] #202: en la consola de Google del cliente OAuth de Vesotel, anadir como URI de redireccion autorizada `https://<host dev>/api/v2/auth/google/callback`, y definir `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` y `GOOGLE_OAUTH_REDIRECT_URI` (esa misma URL) en el `.env` de dev. Hasta entonces el boton "Continuar con Google" falla con 503.

### main (produccion)
- [ ] Antes de desplegar #170: comprobar que el `.env` de produccion define `PRIVATE_KEY` y `PUBLIC_KEY` (mismas comprobaciones que en dev). Sin ellas el backend no arrancara. `ALLOW_EPHEMERAL_JWT_KEYS` no debe estar activado.
- [ ] Comprobar que la variable `NEXT_PUBLIC_CONTACT_EMAIL` existe antes del merge a `main` (es la misma variable de repositorio).
- [ ] #202: anadir `https://<host produccion>/api/v2/auth/google/callback` como URI de redireccion autorizada del cliente OAuth de Vesotel y definir las tres variables `GOOGLE_OAUTH_*` en el `.env` de produccion antes de desplegar.
- [ ] Antes de desplegar la v1.0.0: definir en el `.env` de produccion `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_SUBJECT` (notificaciones push) y `SUPPORT_EMAIL` (reportes de soporte). Ver la tabla de variables.
- [ ] Antes de desplegar las 11 migraciones nuevas desde la v0.29.0 (`b7e1a0d10016` a `b7e1a0d1001e`, `5a8e2c1f9d07` y `6a1d0c9e3b52`): comprobar que el stack de produccion en Komodo define `DEPLOY_ENV=prod` y un `BACKUP_DIR` escribible por el usuario `saas_user` en `${BACKUP_DIR}/pre-migrate` (sin imprimir secretos). Tras desplegar, comprobar que el servicio `migrate` genero el backup automatico (`pg_dump -Fc` validado con `pg_restore --list`, seccion "Migraciones con paso previo" de `docs/operaciones/despliegue.md`). Un volcado manual adicional es opcional. Unica reparacion de datos entre estas 11: `b7e1a0d10016` (R-TAR-07), que se repara a si misma; `backend/scripts/repair_member_is_gross.py` es consulta opcional con `--dry-run`.
- [ ] Bloques con migracion y script de reparacion (PR-06, PR-09, PR-10, PR-11, PR-23): backup y `--apply` previos, segun las secciones 9 y 10 del plan.

## Cambios de comportamiento a comunicar

- PR-19: la empresa activa ya no va en la URL (`?companyId=`). Cambiar de empresa en una pestana la cambia en todas las pestanas abiertas (cookie compartida). Los marcadores o enlaces antiguos con `?companyId=` dejan de filtrar.
- PR-19: el informe de impresion (`/reports/print`) se genera sobre la empresa activa; un administrador de plataforma sin empresa activa ve todas.
