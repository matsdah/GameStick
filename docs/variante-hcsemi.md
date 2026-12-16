# El stick real: placa M8-4LAYOUT-V1.1 con HCSEMI A3101

GStickOS no sirve para este stick. Este documento junta lo que se averiguó el 2026-12-16.

## Placa (fotos de la placa abierta)

- Serigrafía: `M8-4LAYOUT-V1.1 2025.03`.
- SoC: **HCSEMI A3101 BAAC** (QFP de 128 patas), cristal de 24 MHz.
- RAM: Samsung K4B2G1646F (DDR3 de 2 Gbit = 256 MB).
- Flash SPI de 8 patas: tiene el cargador y el logo "Please Insert TF Card ......" con un círculo fijo.
  Ese logo aparece con cualquier SD que no tenga el sistema CubeGM (vacía, exFAT o GStickOS).
- Conectado a la PC sin SD, no aparece ningún dispositivo USB.

GStickOS es para el Hi3798MV100. Esa variante no tiene cargador propio, así que con una SD
incorrecta el televisor dice "sin señal" (issues #1 y #4 del repositorio lucamot/GStickOS).
La SD con GStickOS quedó idéntica a la imagen (`Revisar`: `SISTEMA=IGUAL`), pero esta placa no la usa.

## Sistema de fábrica: SEGAM_066_EM V1.00 (2024-04-18), menú "CubeGM"

Hay copias completas de la tarjeta en archive.org:

- `segam-066-em-v1-20240418-4layout-202507-hcsemi-16gb`: placa 4LAYOUT V1.2 2025.07 / M8 D2 V1 2026.1.
  `SEGAM_066_EM-V1.00-2024-04-18.img.gz`, 10,7 GB. MD5 del .gz `9182525146abfea62b7d5a6061793b35`,
  MD5 del .img `562706df5211e109d5b8803f1ea65e51`.
- `segam_066_em-v1.00-20240418-1508-backup`: copia de 64 GB (26,9 GB en .7z), para 4LAYOUT V1.1 o V1.2.

Según el listado de archivos de la copia de 16 GB:

- La tarjeta es una sola partición **FAT32**, que empieza en el byte 32256 (MBR).
  Windows la lee y la escribe sin herramientas especiales.
- `cubegm\`: el sistema. Contiene:
  - `vmlinux.uImage`, `app.uImage`, `avp.uImage`, `rkgame`, `setting.xml`.
  - Las traducciones `ui_*.cpd`.
  - `cores\`: emuladores `libemu_*.so`, más `config.xml`, `filelist.xml` y `bios\` (neogeo.zip, pgm.zip).
  - `saves\` y `states\`: partidas.
- `roms\<consola>\`: los juegos, un `gamelist.xml` por consola, y las portadas en `images\<nombre>.png`.
  - Consolas: arcade, atari2600, atari5200, atari7800, atarilynx, cps1, cps2, cps3, fbneo, gamegear,
    gb, gba, gbc, genesis, mame, megadrive, nes, nesh, ngpc, pcengine, psx, sfc y snes.
  - Ejemplo en `roms\psx\`: `tekken.img`, `images\tekken.png` y un `.pbp`.

## Probado en el televisor (2026-12-16)

La imagen de 16 GB grabada con `-Modo Fabrica` arranca en la placa M8-4LAYOUT-V1.1: aparecen las consolas y los juegos.

## Detalles leídos de la imagen (idéntica a la SD)

- El primer sector (MBR) está **mezclado a propósito** (patrón `ef be ad de`): Windows ve el disco pero
  ninguna partición, y no muestra la unidad. La FAT32 empieza igual en el sector 63 (byte 32256), y el
  cargador del stick la encuentra ahí. **No** hay que "arreglar" ni formatear la tarjeta desde Windows.
  Desde Ubuntu se monta con `mount -o loop,offset=32256` (o el disco NBD con el mismo offset).
- `roms/<consola>/gamelist.xml`: un `<game>` por juego, con:
  - `gameid`;
  - `path`, por ejemplo `./tekken.img`;
  - `image`, por ejemplo `./images/tekken.png`;
  - `video_id`, `class_type` y `game_type`;
  - `timer`, con el nombre de la consola, por ejemplo `psx`;
  - los nombres por idioma `zh_CN`, `en_US`, `zh_TW` y `ko_KR`;
  - `name`, que es la clave de búsqueda.
- `cubegm/cores/filelist.xml` fuerza un emulador para un archivo puntual (`<file name="roms/..." core="libemu_....so" />`).
- PlayStation usa un PCSX integrado en `cubegm/rkgame`. En `roms/psx` hay `.pbp`, `.img` e `.iso`,
  y ningún `.cue`.
- `cubegm/setting.xml` solo tiene idioma, volumen, FPS y sonidos: **no hay contraseña ni bloqueo**.
