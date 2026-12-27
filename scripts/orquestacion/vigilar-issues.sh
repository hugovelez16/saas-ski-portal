#!/usr/bin/env bash
# Vigila las issues lanzadas y emite una línea por cada cambio: estado del PR de la rama,
# preguntas pendientes del agente y agentes sin avance (pantalla idéntica).
#
# Uso: vigilar-issues.sh
#   ACTIVE_FILE tiene una línea "<rama> <handle>" por issue (la imprime lanzar-issue.sh).
#   Las líneas vacías y las que empiezan por # se ignoran. Se relee en cada ciclo.
#
# Variables de entorno (valor por defecto):
#   REPO         checkout desde el que se ejecuta gh
#                (/home/usuario/00_datos/saas-ski-portal)
#   ORCA         CLI de Orca (${ORCA_CLI_COMMAND:-orca-ide})
#   ACTIVE_FILE  (${XDG_STATE_HOME:-$HOME/.local/state}/saas-ski-portal/active.txt)
#   INTERVALO    segundos entre ciclos (60)
#   MAX_CICLOS   número de ciclos; 0 es sin fin (0)
#   STALL_MIN    minutos con la pantalla igual antes de avisar (15)
#
# Límites:
#   - Solo lee: no responde al agente, no toca issues ni PR y no edita ACTIVE_FILE.
#   - Las preguntas se detectan por la línea "Ask ·" visible en la pantalla del terminal.
#   - El estado se guarda en memoria: al reiniciar vuelve a emitirlo todo.
#   - Una rama con PR MERGED o CLOSED no se vuelve a consultar hasta reiniciar.

REPO="${REPO:-/home/usuario/00_datos/saas-ski-portal}"
ORCA="${ORCA:-${ORCA_CLI_COMMAND:-orca-ide}}"
ACTIVE_FILE="${ACTIVE_FILE:-${XDG_STATE_HOME:-$HOME/.local/state}/saas-ski-portal/active.txt}"
INTERVALO="${INTERVALO:-60}"
MAX_CICLOS="${MAX_CICLOS:-0}"
STALL_MIN="${STALL_MIN:-15}"

# Lee por stdin el JSON de "gh pr list" y escribe el estado en una línea.
formatear_estado() {
    jq -r '
        def valor: if (.conclusion // "") == "" then (.state // "") else .conclusion end;
        if length == 0 then "sin PR"
        else .[0]
            | [.statusCheckRollup[]? | valor] as $v
            | ([$v[] | select(. == "" or . == "PENDING" or . == "EXPECTED")] | length) as $pend
            | ([$v[] | select(. == "FAILURE" or . == "ERROR" or . == "CANCELLED" or . == "TIMED_OUT" or . == "STARTUP_FAILURE" or . == "ACTION_REQUIRED")] | length) as $fail
            | "PR #\(.number) \(.state) pend=\($pend) fail=\($fail)"
        end'
}

main() {
    local -A previo pregunta huella desde avisado terminada ilegible
    local b h json estado pantalla linea clave actual ahora minutos ciclo=0

    if [ ! -f "$ACTIVE_FILE" ]; then
        echo "[ERROR] no existe el fichero de issues activas: $ACTIVE_FILE" >&2
        return 1
    fi
    ACTIVE_FILE="$(realpath -- "$ACTIVE_FILE")"
    if ! cd "$REPO"; then
        echo "[ERROR] no se puede entrar en el checkout: $REPO" >&2
        return 1
    fi

    while true; do
        ciclo=$((ciclo + 1))
        if [ -r "$ACTIVE_FILE" ]; then
            while read -r -u 3 b h _ || [ -n "$b" ]; do
                [[ -z "$b" || "$b" == \#* ]] && continue
                [ -n "${terminada[$b]:-}" ] && continue

                if ! json="$(gh pr list --head "$b" --state all --json number,state,statusCheckRollup 2>/dev/null)" ||
                    ! estado="$(formatear_estado <<<"$json" 2>/dev/null)" || [ -z "$estado" ]; then
                    estado="[ERROR] gh"
                fi
                if [ "${previo[$b]:-}" != "$estado" ]; then
                    echo "$b: $estado"
                    previo[$b]="$estado"
                fi
                case "$estado" in
                    *" MERGED "* | *" CLOSED "*)
                        terminada[$b]=1
                        continue
                        ;;
                esac
                [ -n "$h" ] || continue

                if ! json="$("$ORCA" terminal read --terminal "$h" --screen --json 2>/dev/null)" ||
                    ! pantalla="$(jq -r '.result.terminal.tail[]?' <<<"$json" 2>/dev/null)"; then
                    [ -z "${ilegible[$b]:-}" ] && echo "$b: [ERROR] no se puede leer la pantalla del agente (handle=$h)"
                    ilegible[$b]=1
                    huella[$b]=""
                    continue
                fi
                ilegible[$b]=""
                pantalla="$(grep -vE 'Opus|Sonnet|bypass|Cogitated|tokens|[0-9]+s ·|\([0-9]+[ms]' <<<"$pantalla")"

                linea="$(grep -m1 -E 'Ask ·' <<<"$pantalla")"
                clave="${linea:0:120}"
                if [ -n "$clave" ] && [ "${pregunta[$b]:-}" != "$clave" ]; then
                    echo "$b: AGENTE ESPERA RESPUESTA -> $clave"
                fi
                pregunta[$b]="$clave"

                actual="$(md5sum <<<"$pantalla")"
                ahora="$(date +%s)"
                if [ "${huella[$b]:-}" != "$actual" ]; then
                    huella[$b]="$actual"
                    desde[$b]="$ahora"
                    avisado[$b]=""
                else
                    minutos=$(((ahora - ${desde[$b]:-$ahora}) / 60))
                    if [ "$minutos" -ge "$STALL_MIN" ] && [ -z "${avisado[$b]:-}" ]; then
                        echo "$b: SIN AVANCE hace $minutos min (pantalla del agente igual). Revisar."
                        avisado[$b]=1
                    fi
                fi
            done 3<"$ACTIVE_FILE"
        else
            echo "[WARNING] no se puede leer $ACTIVE_FILE" >&2
        fi

        if [ "$MAX_CICLOS" -gt 0 ] && [ "$ciclo" -ge "$MAX_CICLOS" ]; then
            break
        fi
        sleep "$INTERVALO"
    done
    return 0
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
