#!/bin/bash
# Graba la imagen de GameStick en la SD y agranda la partición de datos hasta el final.
# BORRA TODO EL CONTENIDO DEL DISPOSITIVO.
# Uso: instalar.sh <dispositivo> <gamestick.img>
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
source "$AQUI/comun.sh"

DISP="$1"
IMG="$2"
MIN=${GS_MIN_BYTES:-8589934592}     # 8 GiB
MAX=137438953472                     # 128 GiB
LOOP=""
trap '[ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null || true' EXIT

[ -b "$DISP" ] || { echo "Error: $DISP no es un dispositivo de bloque." >&2; exit 1; }
[ -f "$IMG" ] || { echo "Error: no existe la imagen $IMG." >&2; exit 1; }
TAM=$(blockdev --getsize64 "$DISP")
if [ "$TAM" -lt "$MIN" ] || [ "$TAM" -gt "$MAX" ]; then
    echo "Error: $DISP mide $TAM bytes, fuera de lo esperado para la SD ($MIN a $MAX)." >&2
    exit 1
fi
[ "$(stat -c %s "$IMG")" -lt "$TAM" ] || { echo "Error: la imagen no entra en $DISP." >&2; exit 1; }

echo "Grabando el sistema en $DISP..."
dd if="$IMG" of="$DISP" bs=4M conv=fsync status=none
blockdev --flushbufs "$DISP"

echo "Agrandando la partición de datos..."
LOOP=$(losetup -f --show -o "$OFFSET_DATOS" "$DISP")
rc=0; e2fsck -fy "$LOOP" >/dev/null 2>&1 || rc=$?
[ $rc -le 1 ] || { echo "Error: e2fsck falló ($rc)." >&2; exit 1; }
resize2fs "$LOOP" >/dev/null 2>&1
# La etiqueta va al final: si la instalación se corta antes, actualizar no acepta la SD.
e2label "$LOOP" "$ETIQUETA_DATOS"
losetup -d "$LOOP"; LOOP=""

[ "$(etiqueta_datos "$DISP")" = "$ETIQUETA_DATOS" ] || { echo "Error: la SD no quedó con la etiqueta $ETIQUETA_DATOS." >&2; exit 1; }
echo "INSTALADO"
