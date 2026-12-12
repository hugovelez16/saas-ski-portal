# Probar la aplicacion en local

Guia rapida para levantar el entorno completo de desarrollo en Docker Compose (`postgres`, `redis`, `backend`, `frontend` y `gateway`) con datos de prueba en la empresa `Demo`.

Requisitos previos: `git`, Docker y el plugin Docker Compose (`docker compose`).

## Prompt para un agente de IA

Copia y pega este prompt en tu agente de codificacion local para que prepare, levante y verifique la aplicacion:

```text
Levanta saas-ski-portal en local siguiendo exactamente estos pasos y sin omitir ninguna comprobacion:

1. Repositorio:
   - Si no estas ya dentro de una copia local de https://github.com/hugovelez16/saas-ski-portal.git, clonalo con `git clone https://github.com/hugovelez16/saas-ski-portal.git` y entra en su directorio raiz.

2. Requisitos de Docker:
   - Comprueba que `docker --version`, `docker compose version` y `docker info` funcionan correctamente.
   - Si Docker o Compose no estan instalados o el daemon no responde, detente e indicalo al usuario.

3. Variables de entorno (`.env`):
   - Si no existe `.env`, copia `.env.example` a `.env` (`cp .env.example .env`). Si ya existe `.env`, no lo sobrescribas sin preguntar.
   - Genera valores aleatorios al momento (nunca uses literales fijos ni ejemplos copiados) para:
     * `POSTGRES_PASSWORD`: p. ej. con `python3 -c "import secrets; print(secrets.token_hex(16))"`
     * `INITIAL_ADMIN_PASSWORD`: p. ej. con `python3 -c "import secrets; print(secrets.token_urlsafe(20))"`
     * `INITIAL_ADMIN_EMAIL`: un correo bajo `@example.com` generado o unico para esta prueba (nunca uses dominios `.test`, `.local` ni `.invalid`).
   - Escribe esos valores en `.env`. Si el usuario quiere probar el inicio de sesion real con ese administrador en lugar del acceso rapido de desarrollo, pon `DEV_LOGIN_BYPASS=false` y `NEXT_PUBLIC_DEV_LOGIN_BYPASS=false` en `.env`.
   - No imprimas el contenido completo de `.env` ni escribas credenciales en ficheros versionados.

4. Arranque, migraciones y sembrado inicial:
   - Ejecuta `./bin/dev` y espera a que los contenedores `postgres` y `backend` esten sanos.
   - Ejecuta `./bin/migrate`.
   - Ejecuta `./bin/seed`.

5. Datos de prueba en la empresa Demo:
   - Simula primero sin escribir en base de datos:
     `docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data --dry-run`
   - Si la simulacion termina con codigo 0, ejecuta el sembrado real:
     `docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data`
   - REGLA ESTRICTA: no insertes datos por tu cuenta (ni mediante SQL directo, ni llamadas a la API, ni scripts propios). Utiliza unicamente `./bin/seed` y `scripts.seed_demo_data`.

6. Verificacion contra el gateway:
   - Comprueba el estado del backend a traves del gateway (puerto definido en `GATEWAY_PORT`, por defecto `8080`):
     `curl -fsS http://localhost:${GATEWAY_PORT:-8080}/health`
   - Comprueba que el frontend responde a traves del gateway:
     `curl -fsSI http://localhost:${GATEWAY_PORT:-8080}/`

7. Resumen final:
   - Devuelve al usuario unicamente:
     * La URL local de acceso (`http://localhost:${GATEWAY_PORT:-8080}`).
     * El `INITIAL_ADMIN_EMAIL` y la `INITIAL_ADMIN_PASSWORD` generados en el paso 3.
     * El resumen impreso por `scripts.seed_demo_data`.
     * Recordatorio de comandos utiles: `./bin/logs` para ver logs y `./bin/stop` para detener el entorno.
```

## Notas

- **Claves JWT en desarrollo**: `docker-compose.dev.yml` activa `ALLOW_EPHEMERAL_JWT_KEYS=true`, por lo que el backend genera un par RSA efimero en memoria sin necesidad de crear ficheros en `backend/keys/`.
- **Datos creados por el seed demo**: `scripts.seed_demo_data` es idempotente, actua solo sobre la empresa `Demo` y crea 12 monitores bajo `@example.com` con contrasenas generadas al ejecutar y turnos de ejemplo en dos meses. El detalle completo esta en [datos-de-prueba.md](datos-de-prueba.md).
- **Servicios externos opcionales**: sin configurar las variables de correo SMTP, Google OAuth (`GOOGLE_OAUTH_*`), Web Push (`VAPID_*`) o asistente de ayuda (`ASSISTANT_PROVIDER` y `CLAUDE_CODE_OAUTH_TOKEN`), la aplicacion arranca y funciona con normalidad; unicamente esos canales opcionales quedan desactivados.
