#!/bin/bash
# Prueba de con_sd.sh: una "tarjeta" (archivo) prestada por pc/prestar_disco.py vía NBD,
# igual que hace Windows con la SD real. La imagen de fábrica de prueba imita a la de CubeGM:
# primer sector mezclado (sin tabla de particiones) y una FAT32 en el byte 32256.
# Uso: test_con_sd.sh
set -uo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
PC="$AQUI/../pc"
PRESTAR="$PC/prestar_disco.py"
W=/root/gs/w/test_con_sd
PUERTO=10899
FALLAS=0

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
mirar() {  # <tarjeta> <ruta dentro de la FAT32>: imprime su contenido
    mount -t vfat -o ro,loop,offset=32256,utf8 "$1" "$W/m" && cat "$W/m/$2" 2>/dev/null
    umount "$W/m" 2>/dev/null
}
generar() {  # arma $GEN desde $W/bib con el generador real
    rm -rf "$W/.generado"
    python3 -c "import sys; sys.path.insert(0, '$PC'); import gamestick; gamestick.generar(sys.argv[1], sys.argv[2])" \
        "$W/bib" "$PC/consolas.json" >/dev/null
}
limpiar() { mountpoint -q "$W/m" && umount "$W/m"; nbd-client -d /dev/nbd0 >/dev/null 2>&1; pkill -f "$PRESTAR" 2>/dev/null; true; }
trap limpiar EXIT

rm -rf "$W"; mkdir -p "$W/m" "$W/f" "$W/bib/juegos/psx" "$W/bib/portadas/psx" "$W/bib/partidas/saves/PS"
GEN="$W/.generado/cubegm"

# --- imagen de fábrica de prueba ---
truncate -s $((100 * 1024**2)) "$W/fabrica.img"
printf '\xef\xbe\xad\xde%.0s' $(seq 128) | dd of="$W/fabrica.img" conv=notrunc status=none
L=$(losetup -f --show -o 32256 "$W/fabrica.img")
mkfs.vfat -F 32 "$L" >/dev/null
for s in 0 6; do printf '%11s' '' | dd of="$L" bs=1 seek=$((s * 512 + 71)) conv=notrunc status=none; done  # etiqueta como la de fábrica: 11 espacios
mount -t vfat -o utf8 "$L" "$W/f"
mkdir -p "$W/f/cubegm/saves/PS" "$W/f/roms/psx/images" "$W/f/roms/nes"
echo ELF > "$W/f/cubegm/rkgame"
echo fabrica > "$W/f/roms/psx/tekken.img"
echo fabrica > "$W/f/roms/psx/古墓丽影.pbp"
echo fab > "$W/f/roms/psx/images/tekken.png"
echo fabrica > "$W/f/roms/nes/Contra.zip"
echo fabrica-partida > "$W/f/cubegm/saves/PS/tekken.mcr"
umount "$W/f"; losetup -d "$L"
gzip -kf "$W/fabrica.img"

printf 'FILE "Crash.bin" BINARY\n' > "$W/bib/juegos/psx/Crash.cue"
echo bin > "$W/bib/juegos/psx/Crash.bin"
echo PNG > "$W/bib/portadas/psx/Crash.png"
echo spyro > "$W/bib/partidas/saves/PS/Spyro.mcr"
generar

# --- reinstalar: graba la fábrica, pone la biblioteca y devuelve las partidas ---
truncate -s $((1024**3)) "$W/t1.card"
prestar "$W/t1.card"
verificar "reinstalar por NBD termina bien" 'con_sd reinstalar "$W/bib" "$GEN" "$W/fabrica.img.gz"'
verificar "el primer sector quedó igual al de fábrica" 'cmp -s -n 512 "$W/fabrica.img" "$W/t1.card"'
verificar "el sistema quedó en la tarjeta" '[ "$(mirar "$W/t1.card" cubegm/rkgame)" = ELF ]'
verificar "el juego de la biblioteca llegó (el .cue como .img)" '[ "$(mirar "$W/t1.card" roms/psx/Crash.img)" = bin ]'
verificar "los juegos de fábrica se fueron" '[ -z "$(mirar "$W/t1.card" roms/psx/tekken.img)" ] && [ -z "$(mirar "$W/t1.card" roms/nes/Contra.zip)" ]'
verificar "la portada llegó" '[ "$(mirar "$W/t1.card" roms/psx/images/Crash.png)" = PNG ]'
verificar "las partidas de la PC volvieron a la SD" '[ "$(mirar "$W/t1.card" cubegm/saves/PS/Spyro.mcr)" = spyro ]'
verificar "nbd0 quedó libre" '! nbd-client -c /dev/nbd0 >/dev/null 2>&1'

# --- actualizar: juego nuevo y partida nueva hecha en el stick ---
mount -t vfat -o loop,offset=32256,utf8 "$W/t1.card" "$W/m"
echo nueva > "$W/m/cubegm/saves/PS/Crash.mcr"; umount "$W/m"
echo pbp > "$W/bib/juegos/psx/Spyro.pbp"
generar
prestar "$W/t1.card"
verificar "actualizar por NBD termina bien" 'con_sd actualizar "$W/bib" "$GEN"'
verificar "el juego nuevo llegó" '[ "$(mirar "$W/t1.card" roms/psx/Spyro.pbp)" = pbp ]'
verificar "la partida nueva se respaldó en la PC" '[ "$(cat "$W/bib/partidas/saves/PS/Crash.mcr")" = nueva ]'

# --- reinstalar sobre una SD con CubeGM: la partida que solo estaba en la SD no se pierde ---
mount -t vfat -o loop,offset=32256,utf8 "$W/t1.card" "$W/m"
echo solo-en-la-sd > "$W/m/cubegm/saves/PS/Crash.mcr"; umount "$W/m"
prestar "$W/t1.card"
verificar "reinstalar sobre una SD con el sistema termina bien" 'con_sd reinstalar "$W/bib" "$GEN" "$W/fabrica.img.gz"'
verificar "la partida que solo estaba en la SD quedó en la PC" '[ "$(cat "$W/bib/partidas/saves/PS/Crash.mcr")" = solo-en-la-sd ]'
verificar "y volvió a la SD reinstalada" '[ "$(mirar "$W/t1.card" cubegm/saves/PS/Crash.mcr)" = solo-en-la-sd ]'

# --- reinstalar no borra una SD con el sistema que no se puede leer ---
cp "$W/t1.card" "$W/t5.card"
printf '\xff\xff\xff\x7f' | dd of="$W/t5.card" bs=1 seek=$((32256 + 44)) conv=notrunc status=none  # cluster raíz imposible
ANTES=$(sha256sum < "$W/t5.card")
prestar "$W/t5.card"
con_sd reinstalar "$W/bib" "$GEN" "$W/fabrica.img.gz"; RC=$?
verificar "SD ilegible: reinstalar devuelve 7 sin borrarla (código $RC)" '[ $RC -eq 7 ] && [ "$(sha256sum < "$W/t5.card")" = "$ANTES" ]'
prestar "$W/t5.card"
verificar "con sin-respaldo, reinstalar la graba igual" 'con_sd reinstalar "$W/bib" "$GEN" "$W/fabrica.img.gz" sin-respaldo && [ "$(mirar "$W/t5.card" cubegm/rkgame)" = ELF ]'

# --- partida dañada (el stick se apagó mientras la agrandaba): la FAT dice 128 KB pero anota 32 KB ---
cp "$W/t1.card" "$W/t6.card"
head -c 131072 /dev/urandom > "$W/partida"
mount -t vfat -o loop,offset=32256,utf8 "$W/t6.card" "$W/m"
head -c 32768 "$W/partida" > "$W/m/cubegm/saves/Roto.sav"
INICIO=$(python3 -c '
import fcntl, os, struct, sys
fd = os.open(sys.argv[1], os.O_RDONLY)
b = struct.unpack("i", fcntl.ioctl(fd, 2, struct.pack("i", 0)))[0]
print(b * struct.unpack("i", fcntl.ioctl(fd, 1, struct.pack("i", 0)))[0])' "$W/m/cubegm/saves/Roto.sav")
umount "$W/m"
dd if="$W/partida" of="$W/t6.card" bs=4096 iflag=skip_bytes oflag=seek_bytes skip=32768 \
   seek=$((32256 + INICIO + 32768)) conv=notrunc status=none                 # el resto, seguido, sin anotar
python3 -c '
import struct, sys
d = open(sys.argv[1], "r+b"); datos = d.read(64 * 2**20)
i = datos.find(b"ROTO    SAV"); d.seek(i + 28); d.write(struct.pack("<I", 131072))' "$W/t6.card"
ANTES=$(sha256sum < "$W/t6.card")
prestar "$W/t6.card"
con_sd actualizar "$W/bib" "$GEN"; RC=$?
verificar "partida dañada: actualizar devuelve 9 sin cambiar la SD (código $RC)" '[ $RC -eq 9 ] && [ "$(sha256sum < "$W/t6.card")" = "$ANTES" ]'
verificar "y no deja un pedazo de la partida en la PC" '[ ! -e "$W/bib/partidas/saves/Roto.sav" ]'
prestar "$W/t6.card"
verificar "reparar termina bien" 'con_sd reparar "$W/bib"'
verificar "reparar informa que reparó" 'grep -q "REPARADA=SI" "$W/salida.txt"'
verificar "rescató la partida entera" 'cmp -s "$W/partida" "$(ls "$W"/respaldo/reparar-sd/*/rescate/saves/Roto.sav | head -1)"'
verificar "guardó las tablas de la SD antes de reparar" '[ -s "$(ls "$W"/respaldo/reparar-sd/*/tablas-fat.img | head -1)" ]'
verificar "el sistema de archivos quedó sano" 'L=$(losetup -f --show -r -o 32256 "$W/t6.card"); fsck.fat -n "$L" >"$W/fsck.txt" 2>&1; losetup -d "$L"; python3 "$PC/reparar.py" problemas "$W/fsck.txt"'
verificar "la etiqueta quedó como la de fábrica" '[ "$(dd if="$W/t6.card" bs=1 skip=$((32256 + 71)) count=11 status=none)" = "           " ]'
verificar "las demás partidas siguen" '[ "$(mirar "$W/t6.card" cubegm/saves/PS/Crash.mcr)" = solo-en-la-sd ]'
verificar "nbd0 y el loop quedaron libres" '! nbd-client -c /dev/nbd0 >/dev/null 2>&1 && ! losetup -j /dev/nbd0 | grep -q .'
prestar "$W/t6.card"
verificar "después de reparar, actualizar anda" 'con_sd actualizar "$W/bib" "$GEN"'
ANTES=$(sha256sum < "$W/t6.card")
prestar "$W/t6.card"
verificar "reparar una SD sana no cambia nada" 'con_sd reparar "$W/bib" && grep -q "REPARADA=NO_HACIA_FALTA" "$W/salida.txt" && [ "$(sha256sum < "$W/t6.card")" = "$ANTES" ]'

# --- revisar (solo lee) ---
prestar "$W/t1.card"
ANTES=$(sha256sum < "$W/t1.card")
verificar "revisar por NBD termina bien" 'con_sd revisar'
verificar "revisar informa tamaño, sistema y juegos" 'grep -q "TAMANO=$((1024**3))" "$W/salida.txt" && grep -q "CUBEGM=SI" "$W/salida.txt" && grep -q "JUEGOS=2" "$W/salida.txt"'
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

# --- grabar la imagen de fábrica sola ---
truncate -s $((1024**3)) "$W/t4.card"
prestar "$W/t4.card"
verificar "grabar una imagen .gz por NBD termina bien" 'con_sd grabar "$W/fabrica.img.gz"'
verificar "la tarjeta es la imagen" 'cmp -s -n $((100 * 1024**2)) "$W/fabrica.img" "$W/t4.card"'
verificar "grabar informa que verificó la copia" 'grep -q "GRABADO=VERIFICADO" "$W/salida.txt"'
prestar "$W/t4.card"
verificar "grabar rechaza una imagen que no existe" '! con_sd grabar /dev/null/no-existe.img.gz'

# --- errores ---
truncate -s $((1024**3)) "$W/t2.card"
prestar "$W/t2.card"
ANTES=$(sha256sum < "$W/t2.card")
con_sd actualizar "$W/bib" "$GEN"; RC=$?
verificar "tarjeta sin el sistema: actualizar devuelve 2 sin escribir" '[ $RC -eq 2 ] && [ "$(sha256sum < "$W/t2.card")" = "$ANTES" ]'
prestar "$W/t2.card"
con_sd revisar
verificar "revisar detecta una tarjeta sin el sistema" 'grep -q "CUBEGM=NO" "$W/salida.txt"'
verificar "nbd0 quedó libre después de un error" '! nbd-client -c /dev/nbd0 >/dev/null 2>&1'

GS_ESPERA_NBD=3 timeout 30 bash "$AQUI/con_sd.sh" $PUERTO revisar >/dev/null 2>&1; RC=$?
verificar "sin Windows del otro lado: falla en vez de colgarse (código $RC)" '[ $RC -ne 0 ] && [ $RC -ne 124 ]'

echo "FALLAS: $FALLAS"
exit $FALLAS
