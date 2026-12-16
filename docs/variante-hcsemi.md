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

Pendiente: el formato exacto de `gamelist.xml`; si el menú tiene contraseña o explorador de archivos;
si el sistema funciona en una FAT32 nueva que ocupe toda la tarjeta.
