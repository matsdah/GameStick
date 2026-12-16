#!/bin/bash
# Arma la imagen de GameStick a partir de GStickOS: hace que RetroArch cargue la
# configuración de gamestick/ (la etiqueta GAMESTICK la pone instalar.sh al terminar).
# Uso: armar.sh <GStickOS base.img> <salida.img>
set -euo pipefail

BASE="$1"
SALIDA="$2"
OFFSET_ROOTFS=10485760
TAMANO_ROOTFS=134217728
OFFSET_DATOS=144703488
PUNTO="$(mktemp -d)"
LOOP_R=""
LOOP_D=""

limpiar() {
    mountpoint -q "$PUNTO" && umount "$PUNTO"
    [ -n "$LOOP_R" ] && losetup -d "$LOOP_R" 2>/dev/null
    [ -n "$LOOP_D" ] && losetup -d "$LOOP_D" 2>/dev/null
    rmdir "$PUNTO" 2>/dev/null || true
}
trap limpiar EXIT

cp --sparse=always "$BASE" "$SALIDA.tmp"

reparar() {  # e2fsck: 0 = limpio, 1 = corregido; más es error
    local rc=0
    e2fsck -fy "$1" >/dev/null 2>&1 || rc=$?
    [ $rc -le 1 ] || { echo "e2fsck falló ($rc) en $1" >&2; exit 1; }
}

LOOP_R=$(losetup -f --show -o $OFFSET_ROOTFS --sizelimit $TAMANO_ROOTFS "$SALIDA.tmp")
reparar "$LOOP_R"  # la rootfs de GStickOS 1.0.1 trae inodos huérfanos del armado
mount "$LOOP_R" "$PUNTO"
cat > "$PUNTO/usr/bin/retroarch_starter.sh" <<'EOF'
#!/bin/sh
# GameStick: lanza RetroArch con la configuración de /mnt/extended/gamestick si existe.
while true; do
    if ! pidof retroarch_angle >/dev/null; then
        echo "Application not running! Restarting..." >> /var/log/retroarch_starter.log
        EXTRA=""
        for f in /mnt/extended/gamestick/sistema/gamestick.cfg /mnt/extended/gamestick/config/mis-ajustes.cfg; do
            if [ -f "$f" ]; then
                if [ -z "$EXTRA" ]; then EXTRA="$f"; else EXTRA="$EXTRA|$f"; fi
            fi
        done
        if [ -n "$EXTRA" ]; then
            HOME=/root USER=root /mnt/extended/retroarch_angle -c /root/.config/retroarch/retroarch.cfg --appendconfig "$EXTRA" >> /var/log/retroarch_starter.log 2>&1
        else
            HOME=/root USER=root /mnt/extended/retroarch_angle -c /root/.config/retroarch/retroarch.cfg >> /var/log/retroarch_starter.log 2>&1
        fi
    fi
    sleep 5  # Check every 5 seconds
done
EOF
chmod 755 "$PUNTO/usr/bin/retroarch_starter.sh"
umount "$PUNTO"
losetup -d "$LOOP_R"; LOOP_R=""

LOOP_D=$(losetup -f --show -o $OFFSET_DATOS "$SALIDA.tmp")
reparar "$LOOP_D"
e2label "$LOOP_D" ""  # sin etiqueta: instalar.sh pone GAMESTICK recién al terminar
losetup -d "$LOOP_D"; LOOP_D=""

mv "$SALIDA.tmp" "$SALIDA"
echo "Imagen armada: $SALIDA"
