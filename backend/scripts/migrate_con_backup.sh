#!/usr/bin/env bash
# Backup previo a las migraciones Alembic (#189).
#
# Si hay migraciones pendientes (revision actual distinta de heads, o base vacia),
# vuelca la base en formato custom (pg_dump -Fc), verifica el volcado con
# pg_restore --list y solo entonces ejecuta "alembic upgrade head".
#
# Variables:
#   DEPLOY_ENV        prod | dev (obligatorio)
#   POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
#   BACKUP_HOST_DIR   obligatoria en prod (ruta del host donde quedan los backups)
#   BACKUP_MOUNT      punto de montaje del backup dentro del contenedor (def. /backups)
#   TMP_DUMP_DIR      directorio de volcados en dev (def. /tmp)
#   ALEMBIC_CMD       comando de Alembic (def. "python3 -m alembic")
#
# Salidas: 0 si todo OK; 1 si falla alguna comprobacion o paso.

set -euo pipefail
# Que un fallo de "alembic current/heads" dentro de $(...) aborte el script en vez de
# tratarse como base vacia.
shopt -s inherit_errexit
# Los volcados contienen datos personales y hashes: solo legibles por su propietario.
umask 077

ALEMBIC_CMD="${ALEMBIC_CMD:-python3 -m alembic}"
BACKUP_MOUNT="${BACKUP_MOUNT:-/backups}"
TMP_DUMP_DIR="${TMP_DUMP_DIR:-/tmp}"
DEPLOY_ENV="${DEPLOY_ENV:-}"

log_info() {
  echo "[INFO] $*"
}

log_error() {
  echo "[ERROR] $*" >&2
}

case "$DEPLOY_ENV" in
  prod|dev) ;;
  *)
    log_error "DEPLOY_ENV debe ser prod o dev (valor recibido: '${DEPLOY_ENV}')"
    exit 1
    ;;
esac

if [ "$DEPLOY_ENV" = "prod" ] && [ -z "${BACKUP_HOST_DIR:-}" ]; then
  log_error "BACKUP_HOST_DIR es obligatoria en prod; no se migra sin backup"
  exit 1
fi

# Devuelve, una por linea y ordenadas, las revisiones de "alembic <subcomando>".
# Ignora las lineas INFO: solo cuenta la primera palabra hexadecimal al inicio.
revisiones_de() {
  local salida
  # shellcheck disable=SC2086
  salida="$($ALEMBIC_CMD "$1")"
  printf '%s\n' "$salida" | grep -oE '^[0-9a-f]+' | sort -u || true
}

current="$(revisiones_de current)"
heads="$(revisiones_de heads)"

if [ "$current" = "$heads" ] && [ -n "$current" ]; then
  log_info "Sin migraciones pendientes; no se genera backup"
  # shellcheck disable=SC2086
  $ALEMBIC_CMD upgrade head
  exit 0
fi

if [ -z "$current" ]; then
  rev_origen="base"
else
  rev_origen="$(printf '%s\n' "$current" | paste -sd+ -)"
fi

if [ "$DEPLOY_ENV" = "prod" ]; then
  destino_dir="$BACKUP_MOUNT/pre-migrate"
else
  destino_dir="$TMP_DUMP_DIR"
fi
mkdir -p "$destino_dir"

marca="$(date +%Y%m%d-%H%M%S)"
base_nombre="${DEPLOY_ENV}-${POSTGRES_DB}-${marca}-rev-${rev_origen}.dump"
partial="$destino_dir/${base_nombre}.partial"
final="$destino_dir/${base_nombre}"

log_info "Volcando base ${POSTGRES_DB} (revision origen: ${rev_origen}) a ${final}"
if ! PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -Fc \
    -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -f "$partial"; then
  rm -f "$partial"
  log_error "pg_dump fallo; no se migra"
  exit 1
fi

if ! pg_restore --list "$partial" > /dev/null; then
  rm -f "$partial"
  log_error "pg_restore --list fallo sobre el volcado; no se migra"
  exit 1
fi

mv "$partial" "$final"
log_info "Volcado verificado: ${final}"

if ! $ALEMBIC_CMD upgrade head; then
  log_error "alembic upgrade head fallo; backup conservado en ${final}"
  exit 1
fi

if [ "$DEPLOY_ENV" = "prod" ]; then
  log_info "Migraciones aplicadas; backup conservado en ${final}"
else
  rm -f "$final"
  log_info "Migraciones aplicadas; volcado de dev eliminado"
fi
exit 0
