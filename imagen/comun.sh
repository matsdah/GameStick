#!/bin/bash
# Funciones compartidas para acceder a la partición de datos de la SD del GameStick.
# La SD no tiene tabla de particiones: los datos (mmcblk0p5 en el stick) empiezan en el MiB 138.
# La etiqueta GAMESTICK la pone instalar.sh recién al terminar: una instalación cortada no la tiene.

OFFSET_DATOS=144703488
ETIQUETA_DATOS=GAMESTICK

etiqueta_datos() {  # <dispositivo> -> imprime la etiqueta ext de la partición de datos (o nada)
    blkid -p -O "$OFFSET_DATOS" -s LABEL -o value "$1" 2>/dev/null || true
}

montar_datos() {  # <dispositivo> <punto> [ro]: monta los datos solo si tienen la etiqueta GAMESTICK
    # Devuelve 2 si no es una SD de GameStick, 3 si el sistema de archivos tiene errores.
    local disp="$1" punto="$2" modo="${3:-rw}" etiqueta loop rc=0
    etiqueta="$(etiqueta_datos "$disp")"
    if [ "$etiqueta" != "$ETIQUETA_DATOS" ]; then
        echo "Error: $disp no es una SD de GameStick (etiqueta '$etiqueta')." >&2
        return 2
    fi
    mkdir -p "$punto"
    if [ "$modo" = ro ]; then
        loop=$(losetup -f --show -r -o "$OFFSET_DATOS" "$disp")
        mount -o ro,noload "$loop" "$punto" || { losetup -d "$loop"; return 3; }
        return 0
    fi
    loop=$(losetup -f --show -o "$OFFSET_DATOS" "$disp")
    e2fsck -p "$loop" >/dev/null 2>&1 || rc=$?   # repara lo leve (p. ej. un corte de luz guardando)
    if [ $rc -gt 1 ]; then
        losetup -d "$loop"
        echo "Error: la SD tiene errores que no se pueden reparar solos (e2fsck $rc)." >&2
        return 3
    fi
    mount "$loop" "$punto" || { losetup -d "$loop"; return 3; }
}

desmontar_datos() {  # <punto>
    local punto="$1" loop
    mountpoint -q "$punto" || return 0
    loop=$(findmnt -n -o SOURCE "$punto")
    sync
    umount "$punto"
    losetup -d "$loop" 2>/dev/null || true
}

respaldar_desde() {  # <carpeta gamestick en la SD> <biblioteca>: partidas y ajustes por juego SD -> PC
    # Lo que se reemplaza en la PC se guarda en partidas-anteriores/<fecha>/ (nunca se pierde una versión).
    local g="$1" bib="$2" historial
    historial="$bib/partidas-anteriores/$(date +%Y-%m-%d_%H%M%S)"
    mkdir -p "$bib/partidas" "$bib/config/juegos"
    if [ -d "$g/partidas" ]; then
        rsync -rt --modify-window=1 --backup --backup-dir="$historial/partidas" "$g/partidas/" "$bib/partidas/"
    fi
    if [ -d "$g/config/juegos" ]; then
        rsync -rt --modify-window=1 --backup --backup-dir="$historial/config-juegos" "$g/config/juegos/" "$bib/config/juegos/"
    fi
}
