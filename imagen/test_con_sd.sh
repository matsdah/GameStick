#!/bin/bash
# Prueba de con_sd.sh: una "tarjeta" (archivo) prestada por pc/prestar_disco.py vía NBD,
# igual que hace Windows con la SD real.
# Uso: test_con_sd.sh <gamestick.img>
set -uo pipefail

IMG="$1"
AQUI="$(cd "$(dirname "$0")" && pwd)"
PRESTAR="$AQUI/../pc/prestar_disco.py"
source "$AQUI/comun.sh"
W=/root/gs/w/test_con_sd
PUERTO=10899
FALLAS=0
export GS_MIN_BYTES=1073741824

ok()    { echo "OK    $1"; }
falla() { echo "FALLA $1"; FALLAS=$((FALLAS + 1)); }
verificar() { if eval "$2"; then ok "$1"; else falla "$1"; fi; }

prestar() {  # <tarjeta>: presta el archivo en segundo plano, como hace Windows
    python3 "$PRESTAR" "$1" --puerto $PUERTO --espera 30 &
}
con_sd() {  # <args de con_sd.sh>: corre con_sd.sh y espera que el préstamo termine
    local rc=0
    bash "$AQUI/con_sd.sh" $PUERTO "$@" >"$W/salida.txt" 2>&1 || rc=$?
    wait
    return $rc
}
mirar() {  # <tarjeta> <archivo dentro de gamestick/>: imprime su contenido
    local l; l=$(losetup -f --show -r -o $OFFSET_DATOS "$1")
    mount -o ro,noload "$l" "$W/m" && cat "$W/m/gamestick/$2" 2>/dev/null
    umount "$W/m" 2>/dev/null; losetup -d "$l"
}
limpiar() { mountpoint -q "$W/m" && umount "$W/m"; nbd-client -d /dev/nbd0 >/dev/null 2>&1; pkill -f "$PRESTAR" 2>/dev/null; true; }
trap limpiar EXIT

rm -rf "$W"; mkdir -p "$W/m" "$W/bib/juegos/snes" "$W/bib/partidas" "$W/gen"
truncate -s $((3 * 1024**3)) "$W/t1.card"
echo ROM > "$W/bib/juegos/snes/Mario.sfc"
echo 'cfg = "1"' > "$W/gen/gamestick.cfg"

# --- reinstalar a través del préstamo ---
prestar "$W/t1.card"
verificar "reinstalar por NBD termina bien" 'con_sd reinstalar "$W/bib" "$W/gen" "$IMG"'
verificar "la tarjeta quedó con etiqueta GAMESTICK" '[ "$(etiqueta_datos "$W/t1.card")" = GAMESTICK ]'
verificar "cargador grabado igual a la imagen" 'cmp -s -n 10485760 "$IMG" "$W/t1.card"'
verificar "el juego llegó a la tarjeta" '[ "$(mirar "$W/t1.card" juegos/snes/Mario.sfc)" = ROM ]'
verificar "nbd0 quedó libre" '! nbd-client -c /dev/nbd0 >/dev/null 2>&1'

# --- actualizar a través del préstamo ---
echo ROM2 > "$W/bib/juegos/snes/Zelda.sfc"
prestar "$W/t1.card"
verificar "actualizar por NBD termina bien" 'con_sd actualizar "$W/bib" "$W/gen"'
verificar "el juego nuevo llegó a la tarjeta" '[ "$(mirar "$W/t1.card" juegos/snes/Zelda.sfc)" = ROM2 ]'

# --- revisar (solo lee) ---
prestar "$W/t1.card"
ANTES=$(sha256sum < "$W/t1.card")
verificar "revisar por NBD termina bien" 'GS_IMAGEN="$IMG" con_sd revisar'
verificar "revisar informa tamaño y etiqueta" 'grep -q "TAMANO=$((3 * 1024**3))" "$W/salida.txt" && grep -q "ETIQUETA=GAMESTICK" "$W/salida.txt"'
verificar "revisar confirma que el sistema grabado es igual a la imagen" 'grep -q "SISTEMA=IGUAL" "$W/salida.txt"'
verificar "revisar no cambia la tarjeta" '[ "$(sha256sum < "$W/t1.card")" = "$ANTES" ]'
verificar "no muestra mensajes internos de socat" '! grep -q socat "$W/salida.txt"'

# --- probar capacidad (f3probe; borra la tarjeta) ---
truncate -s $((2 * 1024**3)) "$W/t3.card"
prestar "$W/t3.card"
verificar "probar por NBD termina bien" 'con_sd probar'
verificar "probar informa que la tarjeta es buena" 'grep -q "CAPACIDAD=BUENA" "$W/salida.txt"'
prestar "$W/t3.card"
GS_NBD_SOLO_LECTURA=1 con_sd probar; RC=$?
verificar "si no se puede escribir, probar devuelve 6 y no acusa a la tarjeta" '[ $RC -eq 6 ] && ! grep -q "CAPACIDAD=FALSA" "$W/salida.txt"'

# --- grabar una imagen comprimida (sistema de fábrica) ---
head -c $((40 * 1024**2)) /dev/urandom > "$W/fabrica.img"
gzip -kf "$W/fabrica.img"
truncate -s $((2 * 1024**3)) "$W/t4.card"
prestar "$W/t4.card"
verificar "grabar una imagen .gz por NBD termina bien" 'con_sd grabar "$W/fabrica.img.gz"'
verificar "la tarjeta empieza con la imagen" 'cmp -s -n $((40 * 1024**2)) "$W/fabrica.img" "$W/t4.card"'
verificar "grabar informa que verificó la copia" 'grep -q "GRABADO=VERIFICADO" "$W/salida.txt"'
prestar "$W/t4.card"
verificar "grabar rechaza una imagen que no existe" '! con_sd grabar /dev/null/no-existe.img.gz'

# --- errores ---
truncate -s $((2 * 1024**3)) "$W/t2.card"
prestar "$W/t2.card"
con_sd actualizar "$W/bib" "$W/gen"; RC=$?
verificar "tarjeta sin sistema: actualizar devuelve 2" '[ $RC -eq 2 ]'
prestar "$W/t2.card"
GS_IMAGEN="$IMG" con_sd revisar
verificar "revisar detecta una tarjeta sin el sistema" 'grep -q "SISTEMA=DISTINTO" "$W/salida.txt"'
verificar "nbd0 quedó libre después de un error" '! nbd-client -c /dev/nbd0 >/dev/null 2>&1'

GS_ESPERA_NBD=3 timeout 30 bash "$AQUI/con_sd.sh" $PUERTO revisar >/dev/null 2>&1; RC=$?
verificar "sin Windows del otro lado: falla en vez de colgarse (código $RC)" '[ $RC -ne 0 ] && [ $RC -ne 124 ]'

echo "FALLAS: $FALLAS"
exit $FALLAS
