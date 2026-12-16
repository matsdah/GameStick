#!/bin/bash
# Trae a la PC las partidas y ajustes por juego de la SD, sin escribir nada en la SD.
# Si la SD no tiene el sistema del GameStick, no hace nada (no hay qué respaldar).
# Uso: respaldar.sh <dispositivo> <biblioteca>
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
source "$AQUI/comun.sh"

DISP="$1"
BIB="$2"
PUNTO="$(mktemp -d)"
trap 'desmontar_datos "$PUNTO"; rmdir "$PUNTO" 2>/dev/null || true' EXIT

if [ "$(etiqueta_datos "$DISP")" != "$ETIQUETA_DATOS" ]; then
    echo "La SD no tiene el sistema del GameStick: no hay partidas para respaldar."
    exit 0
fi
if ! montar_datos "$DISP" "$PUNTO" ro; then
    echo "No pude leer la SD para respaldar partidas; sigo sin respaldo." >&2
    exit 0
fi
echo "Respaldando partidas y ajustes por juego en la PC..."
respaldar_desde "$PUNTO/gamestick" "$BIB"
echo "RESPALDADO"
