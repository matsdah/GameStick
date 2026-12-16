#!/bin/bash
# Usa la SD que Windows presta por NBD (pc/prestar_disco.py) y corre una acción sobre ella.
# Windows no puede pasarle el lector de tarjetas a Ubuntu: en cambio, Windows abre la SD y
# se conecta a 127.0.0.1:<puerto>, donde este script escucha; Ubuntu la ve como /dev/nbd0.
#
# Uso: con_sd.sh <puerto> actualizar <biblioteca> <generado>
#      con_sd.sh <puerto> reinstalar <biblioteca> <generado> <imagen>
#      con_sd.sh <puerto> revisar          (solo lee: imprime TAMANO= y ETIQUETA=)
#      con_sd.sh <puerto> probar           (BORRA la SD: f3probe mide su capacidad real)
#      con_sd.sh <puerto> grabar <imagen[.gz]> (BORRA la SD: graba la imagen y la verifica)
# Devuelve el código de la acción (2: la SD no tiene el sistema, 3: errores en la SD,
# 5: la SD tiene menos capacidad real de la que dice, 6: no se pudo escribir en la SD).
set -uo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
source "$AQUI/comun.sh"

PUERTO="$1"; ACCION="$2"; shift 2
NBD=/dev/nbd0
SOCK=/run/gamestick-nbd.sock
ESPERA=${GS_ESPERA_NBD:-120}
SOCAT=""

soltar() {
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
        bash "$AQUI/sincronizar.sh" "$NBD" "$1" "$2" || rc=$?
        ;;
    reinstalar)
        bash "$AQUI/respaldar.sh" "$NBD" "$1" || rc=$?
        [ $rc -eq 0 ] && { bash "$AQUI/instalar.sh" "$NBD" "$3" || rc=$?; }
        [ $rc -eq 0 ] && { bash "$AQUI/sincronizar.sh" "$NBD" "$1" "$2" --restaurar || rc=$?; }
        ;;
    revisar)
        echo "TAMANO=$(blockdev --getsize64 "$NBD")"
        echo "ETIQUETA=$(etiqueta_datos "$NBD")"
        # Cargador, kernel y sistema (todo lo anterior a los datos) tienen que ser idénticos a la imagen.
        IMAGEN="${GS_IMAGEN:-/root/gs/gamestick.img}"
        if [ -f "$IMAGEN" ]; then
            if DIF=$(cmp -n "$OFFSET_DATOS" "$IMAGEN" "$NBD" 2>&1); then
                echo "SISTEMA=IGUAL"
            else
                echo "SISTEMA=DISTINTO ($DIF)"
            fi
        fi
        ;;
    grabar)
        IMG="$1"
        if [ ! -f "$IMG" ]; then
            echo "Error: no existe la imagen $IMG." >&2
            rc=1
        else
            case "$IMG" in *.gz) LEER=(zcat "$IMG") ;; *) LEER=(cat "$IMG") ;; esac
            echo "Grabando $(basename "$IMG") en la SD (puede tardar bastante)..."
            "${LEER[@]}" | tee >(wc -c > /tmp/gs-grabados) | dd of="$NBD" bs=4M iflag=fullblock conv=fsync status=none
            ESTADOS=("${PIPESTATUS[@]}")
            sleep 1   # que wc termine de anotar
            if [ "${ESTADOS[0]}" -ne 0 ] || [ "${ESTADOS[2]}" -ne 0 ]; then
                echo "Error: no se pudo grabar la imagen (¿es más grande que la SD?)." >&2
                rc=1
            else
                blockdev --flushbufs "$NBD"
                N=$(cat /tmp/gs-grabados)
                echo "Verificando lo grabado ($((N / 1024**2)) MB)..."
                if cmp -s -n "$N" <("${LEER[@]}") "$NBD"; then
                    echo "GRABADO=VERIFICADO"
                else
                    echo "GRABADO=DISTINTO"
                    rc=1
                fi
            fi
        fi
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
