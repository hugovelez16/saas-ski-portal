# 0. CLI DE CLAUDE CODE (asistente de ayuda, ADR-0013): etapa de solo instalacion. El paquete npm trae
# un binario nativo autonomo (no necesita node en runtime), asi que a la imagen final solo se copia ese
# fichero. Version fijada: para actualizarla se cambia CLAUDE_CODE_VERSION y se revisa docs/operaciones/asistente.md.
FROM node:22-slim AS claude-cli
ARG CLAUDE_CODE_VERSION=2.1.337
RUN npm install -g --omit=dev "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
    && cp "$(npm root -g)/@anthropic-ai/claude-code/bin/claude.exe" /claude \
    && chmod 0755 /claude

# 1. LA BASE: Debian slim (optimizado para Python, sin los problemas de Alpine)
FROM python:3.12-slim

# 1b. VERSION DE LA APP (inyectada por el workflow de CI como build-arg)
ARG APP_VERSION=dev

# 2. VARIABLES DE ENTORNO (Sin caché de bytecode y logs en tiempo real)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive \
    WEB_CONCURRENCY=2 \
    PYTHONPATH=/app:/app/src \
    APP_VERSION=${APP_VERSION}

# 3. DIRECTORIO DE TRABAJO
WORKDIR /app

# 4. DEPENDENCIAS DEL SISTEMA (Librerías necesarias para conectarse a Postgres y curl para healthchecks)
# postgresql-client-16 (repositorio PGDG) aporta pg_dump y pg_restore de la misma version mayor que
# el servidor: pg_dump rechaza volcar un servidor mas nuevo que el cliente. Lo usa
# scripts/migrate_con_backup.sh (backup previo a la migracion, ADR-0010).
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    ca-certificates \
    gnupg \
    && install -d /usr/share/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# 4b. CLI `claude` (binario nativo de la etapa claude-cli). El token va solo por variable de entorno
# (CLAUDE_CODE_OAUTH_TOKEN); nunca se copia a la imagen.
COPY --from=claude-cli /claude /usr/local/bin/claude

# 5. CACHÉ DE DEPENDENCIAS (Instalamos esto ANTES de copiar el código)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# 6. COPIAR EL CÓDIGO FUENTE (Copiamos tu main.py limpio y el resto de tu API)
COPY . .

# 7. SEGURIDAD: USUARIO SIN PRIVILEGIOS ROOT
RUN adduser --disabled-password --gecos "" saas_user \
    && chown -R saas_user:saas_user /app
USER saas_user

# 8. PUERTO EXPUESTO (Para que la red interna de Docker sepa dónde escuchar)
EXPOSE 8000

# 9. ARRANQUE EN PRODUCCIÓN (El control total lo tiene Uvicorn)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]