#!/usr/bin/env bash
# Genera los iconos PNG de la PWA desde frontend/public/brand/vesotel-mark.svg.
# Requiere ImageMagick (magick). Es repetible: sobrescribe los PNG existentes.
#
# Salida:
#   frontend/public/icon-192.png            192x192  fondo transparente (RGBA), marca al 62 %
#   frontend/public/icon-512.png            512x512  fondo transparente (RGBA), marca al 62 %
#   frontend/public/apple-icon.png          180x180  fondo solido #002845 (RGB), marca blanca al 62 %
#   frontend/public/icon-512-maskable.png   512x512  fondo solido #002845 (RGB), marca blanca al 57 % (zona segura)
#
# Los iconos `any` son transparentes; maskable (Android) e iOS no admiten
# transparencia, por eso llevan el color de marca y la marca en blanco (la marca
# es #002845 y sobre ese fondo no se veria).

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SVG_SRC="${ROOT_DIR}/frontend/public/brand/vesotel-mark.svg"
OUT_DIR="${ROOT_DIR}/frontend/public"

# Densidad de renderizado del SVG; alta para que el reescalado sea nitido.
RENDER_DENSITY=1200

# Color de marca (mismo que theme_color del manifest).
BRAND_COLOR="#002845"

if ! command -v magick >/dev/null 2>&1; then
    echo "[ERROR] No se encuentra 'magick' (ImageMagick). Instalalo y vuelve a ejecutar el script." >&2
    exit 1
fi

if [[ ! -f "${SVG_SRC}" ]]; then
    echo "[ERROR] No existe el SVG de origen: ${SVG_SRC}" >&2
    exit 1
fi

# render <lienzo> <porcentaje> <salida> <transparent|brand>
# El ancho de la marca es el porcentaje del lado del lienzo; la altura sigue la proporcion del SVG.
# transparent: marca de color original sobre fondo transparente (PNG RGBA).
# brand: marca blanca sobre fondo solido de marca (PNG RGB sin canal alfa).
render() {
    local side="$1"
    local percent="$2"
    local output="$3"
    local mode="$4"
    local mark_width=$(( (side * percent + 50) / 100 ))

    if [[ "${mode}" == "transparent" ]]; then
        magick -density "${RENDER_DENSITY}" -background none "${SVG_SRC}" \
            -resize "${mark_width}x" \
            -background none -gravity center -extent "${side}x${side}" \
            -define png:color-type=6 \
            "${output}"
    else
        magick -density "${RENDER_DENSITY}" -background none "${SVG_SRC}" \
            -resize "${mark_width}x" \
            -fill white -colorize 100 \
            -background "${BRAND_COLOR}" -gravity center -extent "${side}x${side}" \
            -alpha remove -alpha off \
            -define png:color-type=2 \
            "${output}"
    fi

    echo "[INFO] Generado ${output} (${side}x${side}, ${mode}, marca ${percent} %, ancho ${mark_width} px)"
}

render 180 62 "${OUT_DIR}/apple-icon.png" brand
render 192 62 "${OUT_DIR}/icon-192.png" transparent
render 512 62 "${OUT_DIR}/icon-512.png" transparent
render 512 57 "${OUT_DIR}/icon-512-maskable.png" brand

echo "[INFO] Iconos PWA generados en ${OUT_DIR}"
