#!/bin/bash
# Prueba de armar.sh. Uso: test_armar.sh <GStickOS base.img>
set -uo pipefail

BASE="$1"
AQUI="$(cd "$(dirname "$0")" && pwd)"
W=/root/gs/w/test_armar
SALIDA="$W/test.img"
OFFSET_ROOTFS=10485760
TAMANO_ROOTFS=134217728
OFFSET_DATOS=144703488
FALLAS=0

ok()    { echo "OK    $1"; }
falla() { echo "FALLA $1"; FALLAS=$((FALLAS + 1)); }
limpiar() { umount "$W/rootfs" 2>/dev/null || true; }
trap limpiar EXIT

rm -rf "$W"; mkdir -p "$W/rootfs"

if bash "$AQUI/armar.sh" "$BASE" "$SALIDA"; then ok "armar.sh termina bien"; else falla "armar.sh termina bien"; fi

INFO="$(blkid -p -O $OFFSET_DATOS "$SALIDA" 2>&1)"
[[ "$INFO" != *GAMESTICK* ]] && ok "imagen sin etiqueta GAMESTICK (la pone instalar.sh al final)" || falla "imagen sin etiqueta GAMESTICK: $INFO"
[[ "$INFO" == *'TYPE="ext3"'* ]] && ok "datos siguen en ext3" || falla "datos siguen en ext3: $INFO"

cmp -n $OFFSET_ROOTFS "$BASE" "$SALIDA" >/dev/null && ok "cargador y kernel intactos" || falla "cargador y kernel intactos"
[ "$(stat -c %s "$BASE")" = "$(stat -c %s "$SALIDA")" ] && ok "mismo tamaño que la base" || falla "mismo tamaño que la base"

mount -o ro,loop,offset=$OFFSET_ROOTFS,sizelimit=$TAMANO_ROOTFS "$SALIDA" "$W/rootfs"
STARTER="$W/rootfs/usr/bin/retroarch_starter.sh"
grep -q -- '--appendconfig' "$STARTER" && ok "starter usa --appendconfig" || falla "starter usa --appendconfig"
grep -q '/mnt/extended/gamestick/sistema/gamestick.cfg' "$STARTER" && ok "starter apunta a gamestick.cfg" || falla "starter apunta a gamestick.cfg"
grep -q '/mnt/extended/gamestick/config/mis-ajustes.cfg' "$STARTER" && ok "starter apunta a mis-ajustes.cfg" || falla "starter apunta a mis-ajustes.cfg"
sh -n "$STARTER" && ok "starter sintaxis válida" || falla "starter sintaxis válida"
[ -x "$STARTER" ] && ok "starter ejecutable" || falla "starter ejecutable"
grep -q $'\r' "$STARTER" && falla "starter sin CRLF" || ok "starter sin CRLF"
umount "$W/rootfs"

# Simula el starter con distintos archivos presentes y revisa los argumentos de RetroArch
probar_starter() {
    local presentes="$1" esperado="$2" raiz="$W/sim"
    rm -rf "$raiz"; mkdir -p "$raiz/bin" "$raiz/mnt/extended/gamestick/sistema" "$raiz/mnt/extended/gamestick/config"
    for f in $presentes; do touch "$raiz/mnt/extended/gamestick/$f"; done
    printf '#!/bin/sh\necho "$@" > %s/args\n' "$raiz" > "$raiz/mnt/extended/retroarch_angle"
    chmod +x "$raiz/mnt/extended/retroarch_angle"
    mount -o ro,loop,offset=$OFFSET_ROOTFS,sizelimit=$TAMANO_ROOTFS "$SALIDA" "$W/rootfs"
    sed -e "s#/mnt/extended#$raiz/mnt/extended#g" -e 's/^while true; do/for _ in 1; do/' -e 's/sleep 5.*//' \
        -e 's#/var/log/retroarch_starter.log#/dev/null#g' -e 's/if ! pidof retroarch_angle >\/dev\/null; then/if true; then/' \
        "$W/rootfs/usr/bin/retroarch_starter.sh" > "$raiz/starter.sh"
    umount "$W/rootfs"
    sh "$raiz/starter.sh"
    local args; args="$(cat "$raiz/args" 2>/dev/null | sed "s#$raiz##g")"
    [ "$args" = "$esperado" ] && ok "starter con [$presentes]" || falla "starter con [$presentes]: '$args' != '$esperado'"
}
probar_starter "" "-c /root/.config/retroarch/retroarch.cfg"
probar_starter "sistema/gamestick.cfg" "-c /root/.config/retroarch/retroarch.cfg --appendconfig /mnt/extended/gamestick/sistema/gamestick.cfg"
probar_starter "sistema/gamestick.cfg config/mis-ajustes.cfg" "-c /root/.config/retroarch/retroarch.cfg --appendconfig /mnt/extended/gamestick/sistema/gamestick.cfg|/mnt/extended/gamestick/config/mis-ajustes.cfg"

LOOP_R=$(losetup -f --show -r -o $OFFSET_ROOTFS --sizelimit $TAMANO_ROOTFS "$SALIDA")
e2fsck -fn "$LOOP_R" >/dev/null 2>&1 && ok "rootfs sin errores" || falla "rootfs sin errores"
losetup -d "$LOOP_R"
LOOP_D=$(losetup -f --show -r -o $OFFSET_DATOS "$SALIDA")
e2fsck -fn "$LOOP_D" >/dev/null 2>&1 && ok "datos sin errores" || falla "datos sin errores"
losetup -d "$LOOP_D"

[ -z "$(losetup -a | grep "$W" || true)" ] && ok "sin loops colgados" || falla "sin loops colgados"

echo "FALLAS: $FALLAS"
[ $FALLAS -eq 0 ]
