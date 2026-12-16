#!/bin/bash
# Usa la SD que Windows presta por NBD (pc/prestar_disco.py) y corre una acción sobre ella.
# Windows no puede pasarle el lector de tarjetas a Ubuntu: en cambio, Windows abre la SD y
# se conecta a 127.0.0.1:<puerto>, donde este script escucha; Ubuntu la ve como /dev/nbd0.
#
# Uso: con_sd.sh <puerto> actualizar <biblioteca> <generado>
#      con_sd.sh <puerto> reinstalar <biblioteca> <generado> <imagen>
#      con_sd.sh <puerto> revisar          (solo lee: imprime TAMANO= y ETIQUETA=)
#      con_sd.sh <puerto> probar           (BORRA la SD: f3probe mide su capacidad real)
# Devuelve el código de la acción (2: la SD no tiene el sistema, 3: errores en la SD,
# 5: la SD tiene menos capacidad real de la que dice).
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
if ! nbd-client -unix "$SOCK" "$NBD" -b 512 -t 300 >/dev/null 2>&1; then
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
        ;;
    probar)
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
