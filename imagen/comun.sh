#!/bin/bash
# Funciones compartidas para acceder a la partición de datos de la SD del GameStick.
# La SD no tiene tabla de particiones: los datos (mmcblk0p5 en el stick) empiezan en el MiB 138.

OFFSET_DATOS=144703488
ETIQUETA_DATOS=GAMESTICK

etiqueta_datos() {  # <dispositivo> -> imprime la etiqueta ext de la partición de datos (o nada)
    blkid -p -O "$OFFSET_DATOS" -s LABEL -o value "$1" 2>/dev/null || true
}

montar_datos() {  # <dispositivo> <punto>: monta los datos solo si tienen la etiqueta GAMESTICK
    local disp="$1" punto="$2" etiqueta loop
    etiqueta="$(etiqueta_datos "$disp")"
    if [ "$etiqueta" != "$ETIQUETA_DATOS" ]; then
        echo "Error: $disp no es una SD de GameStick (etiqueta '$etiqueta')." >&2
        return 1
    fi
    mkdir -p "$punto"
    loop=$(losetup -f --show -o "$OFFSET_DATOS" "$disp")
    if ! mount "$loop" "$punto"; then
        losetup -d "$loop"
        return 1
    fi
}

desmontar_datos() {  # <punto>
    local punto="$1" loop
    mountpoint -q "$punto" || return 0
    loop=$(findmnt -n -o SOURCE "$punto")
    sync
    umount "$punto"
    losetup -d "$loop" 2>/dev/null || true
}
