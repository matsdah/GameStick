#!/bin/bash
# Copia la biblioteca de la PC a la SD del GameStick y trae de vuelta partidas y ajustes por juego.
# Uso: sincronizar.sh <dispositivo> <biblioteca> <generado> [--restaurar]
#   --restaurar: además copia partidas y ajustes por juego de la PC a la SD (tras reinstalar).
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
source "$AQUI/comun.sh"

DISP="$1"
BIB="$2"
GEN="$3"
RESTAURAR="${4:-}"
PUNTO="$(mktemp -d)"
trap 'desmontar_datos "$PUNTO"; rmdir "$PUNTO" 2>/dev/null || true' EXIT

[ -d "$BIB" ] || { echo "Error: no existe la biblioteca $BIB." >&2; exit 1; }
[ -f "$GEN/gamestick.cfg" ] || { echo "Error: falta lo generado en $GEN (corré 'generar' primero)." >&2; exit 1; }

montar_datos "$DISP" "$PUNTO" || exit 2
G="$PUNTO/gamestick"
mkdir -p "$G/juegos" "$G/bios" "$G/partidas" "$G/config/juegos" "$G/sistema"
mkdir -p "$BIB/juegos" "$BIB/bios" "$BIB/partidas" "$BIB/config/juegos"

# ext3 guarda fechas con segundos enteros: --modify-window evita recopiar todo cada vez.
RS=(rsync -rt --modify-window=1)

echo "Respaldando partidas y ajustes por juego en la PC..."
"${RS[@]}" "$G/partidas/" "$BIB/partidas/"
"${RS[@]}" "$G/config/juegos/" "$BIB/config/juegos/"

if [ "$RESTAURAR" = "--restaurar" ]; then
    echo "Restaurando partidas y ajustes por juego en la SD..."
    "${RS[@]}" "$BIB/partidas/" "$G/partidas/"
    "${RS[@]}" "$BIB/config/juegos/" "$G/config/juegos/"
fi

echo "Copiando juegos, BIOS y configuración a la SD..."
"${RS[@]}" --delete "$BIB/juegos/" "$G/juegos/"
"${RS[@]}" --delete "$BIB/bios/" "$G/bios/"
"${RS[@]}" --delete "$GEN/" "$G/sistema/"
if [ -f "$BIB/config/mis-ajustes.cfg" ]; then
    "${RS[@]}" "$BIB/config/mis-ajustes.cfg" "$G/config/mis-ajustes.cfg"
else
    rm -f "$G/config/mis-ajustes.cfg"
fi

echo "Terminando de escribir en la SD..."
desmontar_datos "$PUNTO"
echo "SINCRONIZADO"
