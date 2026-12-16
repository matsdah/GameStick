#!/bin/bash
# Muestra cómo está armada por dentro una imagen de GStickOS (solo lectura).
# Uso: inspeccionar.sh <imagen.img>
set -euo pipefail

IMG="$1"
W=/root/gs/w/inspeccion
OFFSET_ROOTFS=$((10 * 1024 * 1024))
TAMANO_ROOTFS=$((128 * 1024 * 1024))
OFFSET_DATOS=$((138 * 1024 * 1024))

limpiar() {
    umount "$W/rootfs" 2>/dev/null || true
    umount "$W/datos" 2>/dev/null || true
}
trap limpiar EXIT

mkdir -p "$W/rootfs" "$W/datos"
mount -o ro,loop,offset=$OFFSET_ROOTFS,sizelimit=$TAMANO_ROOTFS "$IMG" "$W/rootfs"
mount -o ro,loop,offset=$OFFSET_DATOS "$IMG" "$W/datos"
R="$W/rootfs"
D="$W/datos"

echo "== Sector 0 (cargador) y zona MBR"
xxd -l 16 "$IMG"
xxd -s 0x1be -l 66 "$IMG"
echo "== bootargs"
strings -n 8 "$IMG" | grep -m1 '^bootargs=' || true
echo "== Particiones de datos"
blkid -p -O $OFFSET_ROOTFS "$IMG" || true
blkid -p -O $OFFSET_DATOS "$IMG" || true
echo "== S99init"
cat "$R/etc/init.d/S99init"
echo "== retroarch_starter.sh"
cat "$R/usr/bin/retroarch_starter.sh"
echo "== retroarch.cfg (directorios, menú, entrada, video)"
grep -E '^(libretro_directory|libretro_info_path|system_directory|savefile_directory|savestate_directory|playlist_directory|thumbnails_directory|rgui_config_directory|assets_directory|menu_driver|user_language|video_driver|video_fullscreen_x|video_fullscreen_y|input_joypad_driver|input_max_users|input_menu_toggle_gamepad_combo|config_save_on_exit|kiosk_mode_enable)' \
    "$R/root/.config/retroarch/retroarch.cfg" || true
echo "== Contenido de la partición de datos"
ls -la "$D"
du -sh "$D"/* 2>/dev/null || true
echo "== Núcleos"
find "$D" "$R" -name '*_libretro.so' 2>/dev/null | sort
echo "== Versión de RetroArch"
strings "$D/retroarch_angle" | grep -m3 -E '^(1\.[0-9]+\.[0-9]+|RetroArch [0-9])' || true
