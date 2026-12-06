#!/usr/bin/env bash
# Genera los iconos PNG de la PWA desde frontend/public/brand/vesotel-mark.svg.
# Requiere ImageMagick (magick). Es repetible: sobrescribe los PNG existentes.
#
# Salida (fondo blanco solido, sin canal alfa):
#   frontend/public/apple-icon.png          180x180  marca al 62 %
#   frontend/public/icon-192.png            192x192  marca al 62 %
#   frontend/public/icon-512.png            512x512  marca al 62 %
#   frontend/public/icon-512-maskable.png   512x512  marca al 57 % (zona segura)

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SVG_SRC="${ROOT_DIR}/frontend/public/brand/vesotel-mark.svg"
OUT_DIR="${ROOT_DIR}/frontend/public"

# Densidad de renderizado del SVG; alta para que el reescalado sea nitido.
RENDER_DENSITY=1200

if ! command -v magick >/dev/null 2>&1; then
    echo "[ERROR] No se encuentra 'magick' (ImageMagick). Instalalo y vuelve a ejecutar el script." >&2
    exit 1
fi

if [[ ! -f "${SVG_SRC}" ]]; then
    echo "[ERROR] No existe el SVG de origen: ${SVG_SRC}" >&2
    exit 1
fi

# render <lienzo> <porcentaje> <salida>
# El ancho de la marca es el porcentaje del lado del lienzo; la altura sigue la proporcion del SVG.
render() {
    local side="$1"
    local percent="$2"
    local output="$3"
    local mark_width=$(( (side * percent + 50) / 100 ))

    magick -density "${RENDER_DENSITY}" -background none "${SVG_SRC}" \
        -resize "${mark_width}x" \
        -background white -gravity center -extent "${side}x${side}" \
        -alpha remove -alpha off \
        -define png:color-type=2 \
        "${output}"

    echo "[INFO] Generado ${output} (${side}x${side}, marca ${percent} %, ancho ${mark_width} px)"
}

render 180 62 "${OUT_DIR}/apple-icon.png"
render 192 62 "${OUT_DIR}/icon-192.png"
render 512 62 "${OUT_DIR}/icon-512.png"
render 512 57 "${OUT_DIR}/icon-512-maskable.png"

echo "[INFO] Iconos PWA generados en ${OUT_DIR}"
