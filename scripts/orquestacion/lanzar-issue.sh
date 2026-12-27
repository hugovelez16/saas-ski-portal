#!/usr/bin/env bash
# Lanza una issue: crea con Orca su worktree y rama desde origin/develop, arranca un agente
# Claude con el prompt de prompt-agente.txt y comenta la issue cuando el agente lo muestra.
#
# Uso: lanzar-issue.sh <n> <tipo> <descripcion> <sonnet|opus>
#   n            número de la issue
#   tipo         feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert
#   descripcion  minúsculas, números y guiones (ej: reservas-filtro)
#
# Variables de entorno (valor por defecto):
#   REPO        checkout principal, que debe estar en develop
#               (/home/usuario/00_datos/saas-ski-portal)
#   ORCA        CLI de Orca (${ORCA_CLI_COMMAND:-orca-ide})
#   INTENTOS    comprobaciones de la pantalla del agente (5)
#   ESPERA_SEG  segundos antes de cada comprobación (8)
#
# Límites:
#   - No comprueba el máximo de issues en curso, los ficheros compartidos ni las migraciones.
#   - No hace commits, push ni PR.
#   - Si el prompt no aparece en pantalla, termina con error y deja el worktree creado y la
#     label "listo" puesta para revisarlo a mano.
set -euo pipefail

REPO="${REPO:-/home/usuario/00_datos/saas-ski-portal}"
ORCA="${ORCA:-${ORCA_CLI_COMMAND:-orca-ide}}"
INTENTOS="${INTENTOS:-5}"
ESPERA_SEG="${ESPERA_SEG:-8}"

error() {
    echo "[ERROR] $*" >&2
    exit 1
}

[ "$#" -eq 4 ] || error "uso: lanzar-issue.sh <n> <tipo> <descripcion> <sonnet|opus>"
N="$1"
TIPO="$2"
DESC="$3"
MODELO="$4"

[[ "$N" =~ ^[0-9]+$ ]] || error "número de issue no válido: $N"
[[ "$TIPO" =~ ^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)$ ]] || error "tipo no válido: $TIPO"
[[ "$DESC" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || error "descripción no válida: $DESC"
[[ "$MODELO" =~ ^(sonnet|opus)$ ]] || error "modelo no válido: $MODELO (sonnet|opus)"

FICHERO_PROMPT="$(dirname -- "${BASH_SOURCE[0]}")/prompt-agente.txt"
[ -f "$FICHERO_PROMPT" ] || error "no existe el fichero de prompt: $FICHERO_PROMPT"
PROMPT="$(<"$FICHERO_PROMPT")"
PROMPT="${PROMPT//__N__/$N}"

cd "$REPO" || error "no se puede entrar en el checkout principal: $REPO"
RAMA_ACTUAL="$(git branch --show-current)" || error "no se puede leer la rama de $REPO"
[ "$RAMA_ACTUAL" = "develop" ] || error "el checkout principal no está en develop"

RAMA="$TIPO/$N-$DESC"

gh issue edit "$N" --add-label listo >/dev/null || error "no se pudo añadir la label listo a #$N"
git fetch origin >/dev/null 2>&1 || error "falló git fetch origin"

SALIDA="$("$ORCA" worktree create --repo "path:$REPO" --name "$N-$DESC" --no-parent \
    --base-branch origin/develop --branch "$RAMA" --issue "$N" --agent claude \
    --model "$MODELO" --effort medium --setup run --prompt "$PROMPT" --json)" ||
    error "falló orca worktree create para #$N"

RUTA="$(jq -r '.result.worktree.path // empty' <<<"$SALIDA")" || error "respuesta de orca no válida"
[ -n "$RUTA" ] || error "orca no devolvió la ruta del worktree de #$N"
HANDLE_INICIAL="$(jq -r '.result.launch.outcome.handle // empty' <<<"$SALIDA")" || error "respuesta de orca no válida"

HANDLE="$HANDLE_INICIAL"
ARRANCADO=""
for ((intento = 1; intento <= INTENTOS; intento++)); do
    sleep "$ESPERA_SEG"
    HANDLE="$HANDLE_INICIAL"
    if LISTA="$("$ORCA" terminal list --worktree "path:$RUTA" --json)"; then
        VIVO="$(jq -r --arg titulo "Issue $N" '
            [.result.terminals[]? | select(.connected != false)] as $t
            | ([$t[] | select(.agentIdentity == "claude")]
               + [$t[] | select((.title // "") | test("^" + $titulo + "([^0-9]|$)"))])
            | .[0].handle // empty' <<<"$LISTA")" || VIVO=""
        [ -n "$VIVO" ] && HANDLE="$VIVO"
    fi
    [ -n "$HANDLE" ] || continue
    if PANTALLA="$("$ORCA" terminal read --terminal "$HANDLE" --screen --json)" &&
        jq -e --arg n "$N" '(.result.terminal.tail // []) | join("\n")
            | test("issue-work " + $n + "[^0-9]")' <<<"$PANTALLA" >/dev/null; then
        ARRANCADO=1
        break
    fi
done

[ -n "$ARRANCADO" ] || error "#$N: el prompt no aparece en pantalla (handle=$HANDLE); revisar a mano"

gh issue edit "$N" --remove-label listo >/dev/null || error "no se pudo quitar la label listo de #$N"
gh issue comment "$N" --body "En curso. Rama $RAMA, worktree $RUTA." >/dev/null || error "no se pudo comentar en #$N"

echo "OK #$N arrancado handle=$HANDLE"
echo "[INFO] Línea para active.txt: $RAMA $HANDLE"
