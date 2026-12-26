#!/usr/bin/env bash
# Funcion compartida por bin/orca-setup y bin/orca-archive (se hace source).
# project_name <ruta>: imprime el nombre de proyecto Docker Compose del worktree,
# "ski_" + basename de la ruta con los caracteres no alfanumericos en "_" y en
# minusculas. Ejemplo: /x/487-Orca-archive -> ski_487_orca_archive.
# No usa set -e: quien la carga decide su propio modo de error.

project_name() {
    printf 'ski_%s\n' "$(basename "$1" | tr -c 'a-zA-Z0-9\n' '_' | tr 'A-Z' 'a-z')"
}
