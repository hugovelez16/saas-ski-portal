#!/usr/bin/env bash
# Copia a backend/knowledge/ los documentos que lee el asistente de ayuda (#252), para que
# `COPY . .` del Dockerfile (contexto ./backend) los incluya en la imagen. Lista cerrada:
# docs/dominio/*.md, docs/glosario.md, docs/planes-y-precios.md y, en docs/producto/,
# mapa-de-pantallas.md y preguntas-frecuentes.md. Se ejecuta desde la raiz del repo
# o desde cualquier sitio; los workflows de build la llaman antes de construir la imagen del backend.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESTINO="${RAIZ}/backend/knowledge"

rm -rf "${DESTINO}"
mkdir -p "${DESTINO}/dominio" "${DESTINO}/producto"

shopt -s nullglob
dominio=("${RAIZ}"/docs/dominio/*.md)
if [ "${#dominio[@]}" -eq 0 ]; then
    echo "[ERROR] No hay ficheros en docs/dominio/*.md" >&2
    exit 1
fi
producto=("${RAIZ}/docs/producto/mapa-de-pantallas.md" "${RAIZ}/docs/producto/preguntas-frecuentes.md")
origenes=("${dominio[@]}" "${producto[@]}" "${RAIZ}/docs/glosario.md" "${RAIZ}/docs/planes-y-precios.md")
for origen in "${origenes[@]}"; do
    if [ -L "${origen}" ] || [ ! -f "${origen}" ]; then
        echo "[ERROR] ${origen} no es un fichero regular (no se admiten enlaces simbolicos)" >&2
        exit 1
    fi
done
cp "${dominio[@]}" "${DESTINO}/dominio/"
cp "${producto[@]}" "${DESTINO}/producto/"
cp "${RAIZ}/docs/glosario.md" "${RAIZ}/docs/planes-y-precios.md" "${DESTINO}/"

echo "[INFO] Documentos del asistente copiados a backend/knowledge ($(find "${DESTINO}" -type f | wc -l) ficheros)"
