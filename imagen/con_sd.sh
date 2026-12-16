#!/bin/bash
# Usa la SD que Windows presta por NBD (pc/prestar_disco.py) y corre una acción sobre ella.
# Windows no puede pasarle el lector de tarjetas a Ubuntu: en cambio, Windows abre la SD y
# se conecta a 127.0.0.1:<puerto>, donde este script escucha; Ubuntu la ve como /dev/nbd0.
#
# La SD tiene el sistema de fábrica del stick (CubeGM): el primer sector está mezclado a propósito
# (Windows no ve particiones) y la FAT32 empieza en el byte 32256. Ubuntu la monta con ese offset.
#
# Uso: con_sd.sh <puerto> actualizar <biblioteca> <generado>
#      con_sd.sh <puerto> reinstalar <biblioteca> <generado> <imagen de fábrica[.gz]> [sin-respaldo]
#      con_sd.sh <puerto> revisar          (solo lee: imprime TAMANO=, CUBEGM= y JUEGOS=)
#      con_sd.sh <puerto> probar           (BORRA la SD: f3probe mide su capacidad real)
#      con_sd.sh <puerto> grabar <imagen[.gz]> (BORRA la SD: graba la imagen y la verifica)
# Devuelve el código de la acción (2: la SD no tiene el sistema, 3: no se pudo abrir la SD,
# 5: la SD tiene menos capacidad real de la que dice, 6: no se pudo escribir en la SD,
# 7: reinstalar no pudo leer las partidas de la SD y no la borró, 8: los juegos no entran en la SD).
set -uo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
CUBEGM_PY="$AQUI/../pc/cubegm.py"
OFFSET_FAT=32256
PUNTO=/run/gamestick-sd

PUERTO="$1"; ACCION="$2"; shift 2
NBD=/dev/nbd0
SOCK=/run/gamestick-nbd.sock
ESPERA=${GS_ESPERA_NBD:-120}
SOCAT=""

tiene_fat() {  # ¿hay una FAT32 donde CubeGM la pone?
    [ "$(blkid -p -O "$OFFSET_FAT" -s TYPE -o value "$NBD" 2>/dev/null)" = vfat ]
}
montar_sd() {  # [ro]: monta la FAT32 de la SD en $PUNTO (2: no hay FAT, 3: no se pudo montar)
    local modo=rw; [ "${1:-}" = ro ] && modo=ro
    tiene_fat || return 2
    mkdir -p "$PUNTO"
    mount -t vfat -o "$modo,loop,offset=$OFFSET_FAT,utf8" "$NBD" "$PUNTO" || {
        echo "Error: no pude abrir la tarjeta (sistema de archivos dañado)." >&2; return 3; }
}
desmontar_sd() {
    mountpoint -q "$PUNTO" || return 0
    sync
    umount "$PUNTO"
}
grabar_imagen() {  # <imagen[.gz]>: graba la imagen al comienzo de la SD y la verifica
    local img="$1" estados n
    if [ ! -f "$img" ]; then
        echo "Error: no existe la imagen $img." >&2
        return 1
    fi
    case "$img" in *.gz) LEER=(zcat "$img") ;; *) LEER=(cat "$img") ;; esac
    echo "Grabando $(basename "$img") en la SD (puede tardar bastante)..."
    "${LEER[@]}" | tee >(wc -c > /tmp/gs-grabados) | dd of="$NBD" bs=4M iflag=fullblock conv=fsync status=none
    estados=("${PIPESTATUS[@]}")
    sleep 1   # que wc termine de anotar
    if [ "${estados[0]}" -ne 0 ] || [ "${estados[2]}" -ne 0 ]; then
        echo "Error: no se pudo grabar la imagen (¿es más grande que la SD?)." >&2
        return 1
    fi
    blockdev --flushbufs "$NBD"
    n=$(cat /tmp/gs-grabados)
    echo "Verificando lo grabado ($((n / 1024**2)) MB)..."
    if cmp -s -n "$n" <("${LEER[@]}") "$NBD"; then
        echo "GRABADO=VERIFICADO"
    else
        echo "GRABADO=DISTINTO"
        return 1
    fi
}

soltar() {
    desmontar_sd 2>/dev/null || true
    if nbd-client -c "$NBD" >/dev/null 2>&1; then
        sync
        blockdev --flushbufs "$NBD" 2>/dev/null || true
        nbd-client -d "$NBD" >/dev/null 2>&1 || true
    fi
    if [ -n "$SOCAT" ]; then
        for _ in $(seq 20); do kill -0 "$SOCAT" 2>/dev/null || break; sleep 0.25; done
        kill "$SOCAT" 2>/dev/null || true
        wait "$SOCAT" 2>/dev/null || true
    fi
    rm -f "$SOCK"
}
trap soltar EXIT

modprobe nbd
nbd-client -d "$NBD" >/dev/null 2>&1 || true   # por si quedó conectada de una vez anterior
rm -f "$SOCK"

# Primero espera a Windows (TCP); recién entonces crea el socket local para nbd-client.
socat TCP-LISTEN:"$PUERTO",bind=127.0.0.1,reuseaddr UNIX-LISTEN:"$SOCK",unlink-early 2>/dev/null &
SOCAT=$!
LIMITE=$((SECONDS + ESPERA))
until [ -S "$SOCK" ]; do
    if ! kill -0 "$SOCAT" 2>/dev/null || [ $SECONDS -ge $LIMITE ]; then
        echo "Error: Windows no prestó la SD a tiempo." >&2
        exit 1
    fi
    sleep 0.25
done
SOLO_LECTURA=(); [ -n "${GS_NBD_SOLO_LECTURA:-}" ] && SOLO_LECTURA=(-readonly)   # para las pruebas
if ! nbd-client -unix "$SOCK" "$NBD" -b 512 -t 300 "${SOLO_LECTURA[@]}" >/dev/null 2>&1; then
    echo "Error: no pude conectar la SD prestada." >&2
    exit 1
fi
for _ in $(seq 40); do [ "$(blockdev --getsize64 "$NBD" 2>/dev/null || echo 0)" -gt 0 ] && break; sleep 0.25; done

rc=0
case "$ACCION" in
    actualizar)
        montar_sd || rc=$?
        [ $rc -eq 0 ] && { python3 "$CUBEGM_PY" sincronizar "$PUNTO" "$1" "$2" || rc=$?; }
        desmontar_sd
        ;;
    reinstalar)
        # Primero las partidas que tenga la SD, después la fábrica y la biblioteca. Si la SD tiene el
        # sistema pero no se pueden leer sus partidas, no se borra (salvo que se pida sin-respaldo).
        m=0; montar_sd ro 2>/dev/null || m=$?
        if [ $m -eq 0 ]; then
            python3 "$CUBEGM_PY" respaldar "$PUNTO" "$1" || m=3
            desmontar_sd
        fi
        if [ $m -eq 2 ]; then
            echo "La SD no tiene el sistema del stick: no hay partidas para respaldar."
        elif [ $m -ne 0 ] && [ "${4:-}" = sin-respaldo ]; then
            echo "No pude leer las partidas de la SD: se pierden las que estén solo en la SD (las de la PC vuelven)."
        elif [ $m -ne 0 ]; then
            echo "Error: la SD tiene el sistema pero no pude leer sus partidas para respaldarlas. No la borré." >&2
            rc=7
        fi
        [ $rc -eq 0 ] && { grabar_imagen "$3" || rc=$?; }
        [ $rc -eq 0 ] && { montar_sd || rc=$?; }
        [ $rc -eq 0 ] && { python3 "$CUBEGM_PY" sincronizar "$PUNTO" "$1" "$2" --restaurar || rc=$?; }
        desmontar_sd
        ;;
    revisar)
        echo "TAMANO=$(blockdev --getsize64 "$NBD")"
        if montar_sd ro 2>/dev/null; then
            python3 "$CUBEGM_PY" revisar "$PUNTO" || rc=$?
            desmontar_sd
        else
            echo "CUBEGM=NO"
            echo "JUEGOS="
        fi
        ;;
    grabar)
        grabar_imagen "$1" || rc=$?
        ;;
    probar)
        # Antes de medir, una escritura de prueba: si Windows no deja escribir, f3probe diría
        # "dañada" sin que la tarjeta tenga la culpa.
        head -c 1048576 /dev/urandom > /tmp/gs-bloque
        if ! dd if=/tmp/gs-bloque of="$NBD" bs=1M seek=16 count=1 oflag=direct status=none 2>/dev/null \
           || ! blockdev --flushbufs "$NBD" \
           || ! cmp -s /tmp/gs-bloque <(dd if="$NBD" bs=1M skip=16 count=1 iflag=fullblock status=none 2>/dev/null); then
            echo "ESCRITURA=FALLA"
            exit 6
        fi
        echo "Midiendo la capacidad real de la SD (unos minutos)..."
        f3probe --destructive --time-ops "$NBD" 2>&1 | tee /tmp/f3probe.txt
        if grep -q "Good news" /tmp/f3probe.txt; then
            echo "CAPACIDAD=BUENA"
        elif grep -q "Bad news" /tmp/f3probe.txt; then
            echo "CAPACIDAD=FALSA"
            rc=5
        else
            rc=1
        fi
        ;;
    *)
        echo "Error: acción desconocida '$ACCION'." >&2
        rc=1
        ;;
esac
exit $rc
