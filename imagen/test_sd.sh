#!/bin/bash
# Prueba de instalar.sh y sincronizar.sh con "tarjetas" simuladas (archivos + loop).
# Uso: test_sd.sh <gamestick.img>
set -uo pipefail

IMG="$1"
AQUI="$(cd "$(dirname "$0")" && pwd)"
source "$AQUI/comun.sh"
W=/root/gs/w/test_sd
FALLAS=0
LOOPS=()
export GS_MIN_BYTES=1073741824

ok()    { echo "OK    $1"; }
falla() { echo "FALLA $1"; FALLAS=$((FALLAS + 1)); }
verificar() { if eval "$2"; then ok "$1"; else falla "$1"; fi; }

nueva_tarjeta() {  # <nombre> <bytes> -> imprime el loop
    truncate -s "$2" "$W/$1.card"
    local l; l=$(losetup -f --show "$W/$1.card")
    LOOPS+=("$l"); echo "$l"
}
limpiar() {
    mountpoint -q "$W/m" && umount "$W/m"
    for l in "${LOOPS[@]}"; do losetup -d "$l" 2>/dev/null; done
    losetup -a | grep "$W" | cut -d: -f1 | xargs -r -n1 losetup -d
}
trap limpiar EXIT
mirar() { montar_datos "$1" "$W/m"; }
soltar() { desmontar_datos "$W/m"; }

rm -rf "$W"; mkdir -p "$W/m"

# --- instalar ---
T1=$(nueva_tarjeta t1 $((3 * 1024**3)))
verificar "instalar termina bien" 'bash "$AQUI/instalar.sh" "$T1" "$IMG" >/dev/null'
verificar "cargador y kernel iguales a la imagen" 'cmp -n 10485760 "$IMG" "$T1"'
verificar "etiqueta GAMESTICK" '[[ "$(blkid -p -O $OFFSET_DATOS "$T1")" == *LABEL=\"GAMESTICK\"* ]]'
LD=$(losetup -f --show -r -o $OFFSET_DATOS "$T1"); LOOPS+=("$LD")
TAM_FS=$(( $(dumpe2fs -h "$LD" 2>/dev/null | awk -F: '/^Block count/{print $2}') * $(dumpe2fs -h "$LD" 2>/dev/null | awk -F: '/^Block size/{print $2}') ))
losetup -d "$LD"
verificar "datos agrandados hasta el final" '[ $TAM_FS -ge $((3 * 1024**3 - OFFSET_DATOS - 4 * 1024**2)) ]'

T2=$(nueva_tarjeta t2 $((2 * 1024**3)))
mkfs.vfat -I "$T2" >/dev/null 2>&1
verificar "instalar sobre tarjeta formateada por Windows" 'bash "$AQUI/instalar.sh" "$T2" "$IMG" >/dev/null && [[ "$(blkid -p -O $OFFSET_DATOS "$T2")" == *GAMESTICK* ]]'

T3=$(nueva_tarjeta t3 $((512 * 1024**2)))
verificar "instalar rechaza disco demasiado chico" '! bash "$AQUI/instalar.sh" "$T3" "$IMG" >/dev/null 2>&1'
verificar "disco chico queda intacto" 'cmp -s -n $((512 * 1024**2)) "$T3" /dev/zero'

# --- sincronizar ---
BIB="$W/biblioteca"; GEN="$W/generado"
mkdir -p "$BIB/juegos/snes" "$BIB/bios" "$BIB/config" "$BIB/partidas" "$GEN/playlists"
echo rom1 > "$BIB/juegos/snes/Contra.sfc"
echo rom2 > "$BIB/juegos/snes/Ñandú's & Co.sfc"
echo bios > "$BIB/bios/scph1001.bin"
echo 'video_smooth = "true"' > "$BIB/config/mis-ajustes.cfg"
echo 'kiosk_mode_enable = "true"' > "$GEN/gamestick.cfg"
echo '{}' > "$GEN/playlists/Mis juegos.lpl"
echo PC-viejo > "$BIB/partidas/Contra.srm"

T5=$(nueva_tarjeta t5 $((2 * 1024**3)))
dd if="$IMG" of="$T5" bs=4M conv=notrunc status=none
bash "$AQUI/sincronizar.sh" "$T5" "$BIB" "$GEN" >/dev/null 2>&1; RC=$?
verificar "instalación cortada (sin terminar) no se acepta para actualizar" '[ $RC -eq 2 ]'

verificar "sincronizar termina bien" 'bash "$AQUI/sincronizar.sh" "$T1" "$BIB" "$GEN" | grep -q SINCRONIZADO'
mirar "$T1"
G="$W/m/gamestick"
verificar "juego copiado" '[ "$(cat "$G/juegos/snes/Contra.sfc")" = rom1 ]'
verificar "nombre con ñ, tilde, apóstrofe y & intacto" '[ -f "$G/juegos/snes/Ñandú'"'"'s & Co.sfc" ]'
verificar "bios copiada" '[ -f "$G/bios/scph1001.bin" ]'
verificar "mis-ajustes copiado" '[ -f "$G/config/mis-ajustes.cfg" ]'
verificar "gamestick.cfg en sistema" '[ -f "$G/sistema/gamestick.cfg" ]'
verificar "lista en sistema" '[ -f "$G/sistema/playlists/Mis juegos.lpl" ]'
verificar "partidas de la PC no se copian al actualizar" '[ ! -e "$G/partidas/Contra.srm" ]'
verificar "estructura config/juegos creada" '[ -d "$G/config/juegos" ]'
verificar "lo de GStickOS sigue ahí" '[ -x "$W/m/retroarch_angle" ]'
echo SD > "$G/partidas/Contra.srm"
mkdir -p "$G/config/juegos/Snes9x"; echo ajuste > "$G/config/juegos/Snes9x/Contra.cfg"
soltar

rm "$BIB/juegos/snes/Contra.sfc" "$BIB/config/mis-ajustes.cfg"
verificar "segunda sincronización termina bien" 'bash "$AQUI/sincronizar.sh" "$T1" "$BIB" "$GEN" >/dev/null'
verificar "partida del stick llega a la PC" '[ "$(cat "$BIB/partidas/Contra.srm")" = SD ]'
verificar "la versión anterior de la partida queda guardada" 'grep -qx PC-viejo "$BIB"/partidas-anteriores/*/partidas/Contra.srm'
verificar "ajuste por juego llega a la PC" '[ -f "$BIB/config/juegos/Snes9x/Contra.cfg" ]'
mirar "$T1"
verificar "partida del stick no se pisa" '[ "$(cat "$G/partidas/Contra.srm")" = SD ]'
verificar "juego borrado desaparece de la SD" '[ ! -e "$G/juegos/snes/Contra.sfc" ]'
verificar "mis-ajustes borrado desaparece de la SD" '[ ! -e "$G/config/mis-ajustes.cfg" ]'
find "$G" -type f -printf '%P %s %T@ %i\n' | sort > "$W/antes.txt"
soltar

verificar "tercera sincronización (sin cambios) termina bien" 'bash "$AQUI/sincronizar.sh" "$T1" "$BIB" "$GEN" >/dev/null'
mirar "$T1"; find "$G" -type f -printf '%P %s %T@ %i\n' | sort > "$W/despues.txt"; soltar
verificar "sincronizar sin cambios no toca nada" 'cmp -s "$W/antes.txt" "$W/despues.txt"'

# --- respaldar antes de reinstalar ---
mirar "$T1"; echo NUEVA > "$G/partidas/Mario.srm"; soltar
verificar "respaldar trae partidas nuevas a la PC" 'bash "$AQUI/respaldar.sh" "$T1" "$BIB" >/dev/null && [ "$(cat "$BIB/partidas/Mario.srm")" = NUEVA ]'
T6=$(nueva_tarjeta t6 $((2 * 1024**3)))
verificar "respaldar en tarjeta sin sistema no falla" 'bash "$AQUI/respaldar.sh" "$T6" "$BIB" >/dev/null'
verificar "respaldar en tarjeta sin sistema no la toca" 'cmp -s -n $((2 * 1024**3)) "$T6" /dev/zero'

# --- restaurar ---
verificar "restaurar sobre tarjeta recién instalada" 'bash "$AQUI/sincronizar.sh" "$T2" "$BIB" "$GEN" --restaurar >/dev/null'
mirar "$T2"
verificar "restaurar devuelve la partida" '[ "$(cat "$G/partidas/Contra.srm")" = SD ]'
verificar "restaurar devuelve el ajuste por juego" '[ -f "$G/config/juegos/Snes9x/Contra.cfg" ]'
verificar "restaurar copia los juegos" '[ -f "$G/juegos/snes/Ñandú'"'"'s & Co.sfc" ]'
soltar

# --- disco equivocado ---
T4=$(nueva_tarjeta t4 $((2 * 1024**3)))
bash "$AQUI/sincronizar.sh" "$T4" "$BIB" "$GEN" >/dev/null 2>&1; RC=$?
verificar "sincronizar rechaza disco sin GAMESTICK con código 2" '[ $RC -eq 2 ]'
verificar "disco sin GAMESTICK queda intacto" 'cmp -s -n $((2 * 1024**3)) "$T4" /dev/zero'

limpiar; trap - EXIT
verificar "sin loops colgados" '[ -z "$(losetup -a | grep "$W" || true)" ]'
echo "FALLAS: $FALLAS"
[ $FALLAS -eq 0 ]
