# GameStick OS: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el Game Stick Lite 4K arranque desde la SD de 64 GB en un RetroArch bloqueado con una sola lista "Mis juegos" con portadas propias, administrable desde Windows con un script.

**Architecture:** Base GStickOS v1.0.1 (Linux + RetroArch para Hi3798MV100). Un script de WSL reescribe su imagen para que la partición grande de datos sea FAT32 (`GAMESTICK`, montada en `/mnt/extended`) y RetroArch cargue una configuración extra desde ahí. Un script de Python en Windows lee `juegos/` y `portadas/` de la SD y genera la lista, las miniaturas y esa configuración.

**Tech Stack:** Bash + sfdisk/losetup/dosfstools/e2fsprogs en WSL Ubuntu (como root: `wsl -d Ubuntu -u root`); Python 3.12 solo biblioteca estándar, tests con `unittest`; Win32 Disk Imager para grabar; RetroArch de GStickOS.

**Spec:** `docs/superpowers/specs/2026-12-16-gamestick-os-design.md`

## Global Constraints

- Partición de datos: FAT32, etiqueta `GAMESTICK`, montada en el stick en `/mnt/extended` (mismo punto que GStickOS).
- Carpetas en la SD: `juegos/<consola>/`, `portadas/<consola>/`, `bios/`, `config/`, `config/juegos/`, `partidas/`, `.sistema/`, `LEEME.txt`.
- Lista única: archivo `Mis juegos.lpl`, `db_name` de cada entrada `"Mis juegos.lpl"`, miniaturas en `.sistema/thumbnails/Mis juegos/Named_Boxarts/<etiqueta saneada>.png`.
- Saneado de nombres de miniatura: cada carácter de `&*/:` `` ` `` `<>?\|` se reemplaza por `_`.
- Portada = PNG con el mismo nombre base que la ROM: `portadas/snes/Super Mario World (USA).png` ↔ `juegos/snes/Super Mario World (USA).sfc`.
- Nombres repetidos entre consolas: el segundo y siguientes llevan ` (<nombre de consola>)` al final.
- Menú en castellano (`user_language = "3"`), modo kiosco con contraseña, `config_save_on_exit = "false"`.
- Archivos que el script escribe para el stick: UTF-8 sin BOM, fin de línea LF.
- Nunca en git: imágenes (`*.img`, `*.zip`), ROMs, BIOS, `local/`, `pc/ajustes.local.json`.
- El script de la PC nunca escribe fuera de la unidad con etiqueta `GAMESTICK`, y nunca escribe nada si no la encuentra.
- Particiones de sistema con tipo MBR `0x83` (Windows no les asigna letra ni ofrece formatearlas); la de datos `0x0c`.

## Review Focus

1. **Windows ofrece "formatear" al poner la SD.** Así se perdió el sistema original. Esperado: Windows solo muestra `GAMESTICK`, sin avisos. Test en Task 4 (tipos de partición) y Task 7 (prueba real).
2. **ROMs con acentos, ñ, `&`, apóstrofes o mayúsculas en la extensión (`.SFC`).** Esperado: aparecen en la lista, abren y muestran su portada. Tests en Tareas 5 y 6; la Task 3 determina si el kernel monta FAT con UTF-8.
3. **Desenchufar el stick jugando.** Esperado: la partición de datos no queda corrupta ni se pierden más que los últimos segundos. Montaje con `flush`; test en Task 4.
4. **Correr el script sin la SD, o con otra unidad.** Esperado: mensaje claro, cero archivos escritos. Test en Task 6.
5. **Borrar un juego y volver a correr el script.** Esperado: desaparece de la lista y su miniatura también. Test en Task 6.

---

### Task 1: Repositorio y respaldo de BIOS

**Files:**
- Create: `.gitignore`, `local/` (ignorada), `pc/ajustes.example.json`
- Modify: `README.md`

**Interfaces:**
- Produces: `local/bios-respaldo/` con el contenido de `D:\RETROARCH ANDROID TV AB\system`; `pc/ajustes.example.json` con `{"contrasena_menu": "cambiame", "sd": null}`.

- [ ] **Step 1:** Crear `.gitignore` con `local/`, `*.img`, `*.zip`, `pc/ajustes.local.json`, `__pycache__/`.
- [ ] **Step 2:** Copiar `D:\RETROARCH ANDROID TV AB\system` a `local\bios-respaldo\` (`robocopy "D:\RETROARCH ANDROID TV AB\system" local\bios-respaldo /E`).
- [ ] **Step 3: Verificar:** `(Get-ChildItem local\bios-respaldo -Recurse -File).Count` → `141`; `git status --short` no lista nada bajo `local/`.
- [ ] **Step 4:** `README.md`: qué es el proyecto en 3 líneas y link al spec y a este plan.
- [ ] **Step 5: Commit** spec, plan, `.gitignore`, `README.md`, `pc/ajustes.example.json`.

### Task 2: Etapa 0, prueba de hardware (la hace el usuario, con guía)

**Files:** ninguno. Resultado anotado en `docs/gstickos-internals.md` (sección "Prueba de hardware").

**Interfaces:**
- Produces: `local/GStickOS-1.0.1.img` (imagen base descomprimida); cantidad real de sectores de la SD (`SECTORES_SD`, hoy Windows reporta `102398310`); confirmación de que arranca.

- [ ] **Step 1:** Pedir permiso al usuario y descargar `https://github.com/lucamot/GStickOS/releases/download/v1.0.1/GStickOS-1.0.1.zip` a `local/`; descomprimir. Anotar nombre y tamaño del `.img`.
- [ ] **Step 2:** El usuario descarga y corre H2testw sobre la SD (borra la SD; la Task 1 ya respaldó las BIOS). **Pasa** si informa "Test finished without errors" y una capacidad ≥ 48 GB. Si falla: frenar todo y conseguir otra tarjeta.
- [ ] **Step 3:** Confirmar con el usuario antes de borrar la SD; el usuario graba el `.img` con Win32 Disk Imager.
- [ ] **Step 4:** El usuario enchufa el stick. **Pasa** si: arranca en RetroArch, hay imagen estable, ambos joysticks mueven el menú. Anotar resolución de salida y versión de RetroArch (Menú principal → Información). Si no arranca: frenar y volver al diseño.

### Task 3: Inspección de GStickOS

**Files:**
- Create: `imagen/inspeccionar.sh`, `docs/gstickos-internals.md`, `pc/consolas.json`

**Interfaces:**
- Consumes: `local/GStickOS-1.0.1.img`.
- Produces: en `docs/gstickos-internals.md`: salida de `sfdisk -d`, tipo y uso de cada partición, quién monta `/mnt/extended` y con qué opciones (archivo y línea), comando y archivo que lanzan RetroArch, ruta de su `retroarch.cfg`, directorio de núcleos y lista de `*_libretro.so`, si el kernel tiene `vfat` y `nls_utf8` (integrado o módulo), y qué archivos de GStickOS viven en `/mnt/extended`. En `pc/consolas.json`, el formato:

```json
{
  "core_dir": "<directorio de núcleos en el stick>",
  "nombres_utf8": true,
  "consolas": {
    "snes": {"nombre": "Super Nintendo", "core": "snes9x_libretro.so", "extensiones": [".sfc", ".smc", ".zip"]}
  }
}
```

con una entrada por cada consola cuyo núcleo exista en la imagen (como mínimo: nes, snes, megadrive, mastersystem, gamegear, gb, gbc, gba, psx, arcade, n64 si existen).

- [ ] **Step 1:** Instalar herramientas: `wsl -d Ubuntu -u root -- apt-get install -y dosfstools unzip parted`. Verificar: `which mkfs.vfat fsck.vfat parted` devuelve 3 rutas.
- [ ] **Step 2:** `imagen/inspeccionar.sh <img>`: `losetup -P --find --show` de solo lectura, monta cada partición Linux en `/tmp/gs/pN` con `-o ro`, imprime los datos de arriba y desmonta/libera siempre (trap en EXIT).
- [ ] **Step 3: Verificar:** `wsl -d Ubuntu -u root -- bash imagen/inspeccionar.sh local/GStickOS-1.0.1.img` termina con código 0 y `losetup -a` queda vacío después.
- [ ] **Step 4:** Volcar los hallazgos en `docs/gstickos-internals.md` y escribir `pc/consolas.json`. `nombres_utf8` es `true` solo si `nls_utf8` está disponible.
- [ ] **Step 5: Commit.**

### Task 4: Armado de la imagen modificada

**Files:**
- Create: `imagen/armar.sh`, `imagen/test_armar.sh`

**Interfaces:**
- Consumes: hallazgos de `docs/gstickos-internals.md`.
- Produces: `imagen/armar.sh --base <img> --sectores <N> --salida <img>` genera `<salida>` (imagen recortada lista para grabar) y deja `<salida>.completa` (sparse, tamaño `N*512`) solo si se pasa `--conservar-completa`.

Comportamiento de `armar.sh`:
- Copia la tabla y particiones de sistema de la base sin cambios de contenido; las de sistema quedan con tipo `0x83`.
- Reemplaza la partición grande de datos (hoy ext4, `mmcblk0p5` según el FAQ; confirmar en Task 3) por una FAT32 tipo `0x0c`, desde el mismo inicio hasta el último sector de la tarjeta, `mkfs.vfat -F 32 -n GAMESTICK`.
- En la rootfs: el montaje de `/mnt/extended` pasa a `vfat` con `rw,flush,noatime` más `iocharset=utf8` si `nombres_utf8`; el lanzador de RetroArch agrega `--appendconfig "/mnt/extended/.sistema/gamestick.cfg|/mnt/extended/config/mis-ajustes.cfg"` solo para los archivos que existan (si no existe ninguno, arranca como GStickOS original). Lo que GStickOS guardaba en `/mnt/extended` se mueve a la rootfs o se recrea al arrancar, según lo hallado.
- Recorta la salida al primer MiB entero posterior al primer cúmulo de datos de la FAT32 (todo lo que sigue está libre). Algoritmo: `fin = inicio_particion*512 + (reservados + nfats*sectores_por_fat + sectores_por_cumulo) * 512`, redondeado hacia arriba a 1 MiB.

- [ ] **Step 1: Escribir `imagen/test_armar.sh`** que arma con `--sectores 12582912` (6 GiB, para que sea rápido) y verifica:
  - `sfdisk -d` de la salida completa: particiones de sistema `type=83`, datos `type=c`, la última termina en el sector `12582911`.
  - `blkid` de la partición de datos: `TYPE="vfat"` y `LABEL="GAMESTICK"`.
  - En la rootfs montada: la línea de montaje de `/mnt/extended` contiene `vfat` y `flush`; el lanzador contiene `--appendconfig`.
  - Recorte: crear un archivo de 6 GiB lleno de datos aleatorios en los primeros 512 MiB de la partición de datos (simula una SD usada), escribir encima la imagen recortada con `dd conv=notrunc`, y `fsck.vfat -n` sobre esa partición sale con 0 y el directorio raíz está vacío salvo la etiqueta.
  - El tamaño de la imagen recortada es menor que el de la base + 64 MiB.
- [ ] **Step 2:** Correr `wsl -d Ubuntu -u root -- bash imagen/test_armar.sh local/GStickOS-1.0.1.img` → falla porque `armar.sh` no existe.
- [ ] **Step 3:** Implementar `imagen/armar.sh` (con `set -euo pipefail` y trap que desmonta y libera loops).
- [ ] **Step 4:** Correr el test → `OK` en todas las verificaciones; `losetup -a` vacío.
- [ ] **Step 5:** Generar la imagen real: `--sectores <SECTORES_SD de la Task 2> --salida local/gamestick.img`.
- [ ] **Step 6: Commit.**

### Task 5: Script de la PC, lista de juegos

**Files:**
- Create: `pc/gamestick.py`, `pc/tests/test_lista.py`

**Interfaces:**
- Consumes: `pc/consolas.json` (Task 3).
- Produces (en `pc/gamestick.py`):
  - `@dataclass Consola(id: str, nombre: str, core: str, extensiones: list[str])`
  - `@dataclass Juego(consola: Consola, archivo: Path, etiqueta: str)`
  - `cargar_consolas(ruta: Path) -> tuple[str, bool, dict[str, Consola]]` → `(core_dir, nombres_utf8, consolas)`
  - `escanear_juegos(sd: Path, consolas: dict[str, Consola]) -> tuple[list[Juego], list[str]]` → juegos y avisos
  - `nombres_unicos(juegos: list[Juego]) -> list[Juego]`
  - `nombre_miniatura(etiqueta: str) -> str`
  - `armar_playlist(juegos: list[Juego], sd: Path, core_dir: str, montaje: str = "/mnt/extended") -> dict`
  - `escribir_json(datos: dict, ruta: Path) -> None` (UTF-8, LF, `ensure_ascii=False`, indent 2)

- [ ] **Step 1: Escribir `pc/tests/test_lista.py`** (con una SD falsa en `tempfile.TemporaryDirectory`):
  - `test_escanea_solo_extensiones_validas_sin_importar_mayusculas`: `juegos/snes/A.SFC` y `juegos/snes/notas.txt` → 1 juego, etiqueta `"A"`; aviso que menciona `notas.txt`.
  - `test_carpeta_de_consola_desconocida_avisa`: `juegos/xyz/a.bin` → 0 juegos, aviso que menciona `xyz`.
  - `test_nombres_repetidos_entre_consolas`: `snes/Tetris.zip` y `gb/Tetris.zip` → se procesan por id de consola en orden alfabético, así que `gb` queda `"Tetris"` y `snes` queda `"Tetris (Super Nintendo)"`.
  - `test_miniatura_saneada`: `nombre_miniatura("Tom & Jerry: Fury? <1>")` == `"Tom _ Jerry_ Fury_ _1_"`.
  - `test_playlist_formato`: una entrada tiene `path == "/mnt/extended/juegos/snes/Ñandú's Quest (Rev 1).sfc"`, `label == "Ñandú's Quest (Rev 1)"`, `core_path == core_dir + "/snes9x_libretro.so"`, `core_name == "Super Nintendo"`, `crc32 == "DETECT"`, `db_name == "Mis juegos.lpl"`; nivel superior `version == "1.5"`, `default_core_path == ""`, `items` ordenados por `etiqueta.casefold()`.
  - `test_escribir_json_lf_utf8`: el archivo no contiene `b"\r\n"`, no empieza con BOM y contiene `"Ñandú"` literal en UTF-8.
- [ ] **Step 2:** `py -m unittest discover -s pc/tests -v` → FAIL (`ModuleNotFoundError: gamestick`).
- [ ] **Step 3:** Implementar las funciones de arriba.
- [ ] **Step 4:** `py -m unittest discover -s pc/tests -v` → todos `ok`.
- [ ] **Step 5: Commit.**

### Task 6: Script de la PC, portadas, configuración y ejecución

**Files:**
- Modify: `pc/gamestick.py`
- Create: `pc/retroarch-base.cfg`, `pc/LEEME.txt`, `pc/tests/test_sd.py`, `Actualizar GameStick.bat`

**Interfaces:**
- Consumes: Task 5.
- Produces:
  - `buscar_sd(forzada: str | None = None) -> Path | None`: unidad con etiqueta exacta `GAMESTICK` (vía `ctypes.windll.kernel32.GetVolumeInformationW` sobre `A:`–`Z:`); si `forzada` no tiene esa etiqueta, devuelve `None`; si hay más de una, `None`.
  - `preparar_sd(sd: Path, consolas: dict[str, Consola]) -> None`: crea las carpetas de Global Constraints y `juegos/<id>`, `portadas/<id>` por consola; copia `pc/LEEME.txt` solo si no existe.
  - `sincronizar_portadas(juegos: list[Juego], sd: Path) -> list[str]`: copia cada portada a la carpeta de miniaturas con el nombre saneado de su etiqueta; borra de esa carpeta los PNG que ya no corresponden a ningún juego; devuelve avisos de "juego sin portada" y "portada sin juego".
  - `escribir_cfg(sd: Path, contrasena: str, base: Path) -> None`: `base` con `{contrasena}` reemplazado → `.sistema/gamestick.cfg` (LF).
  - `main(argv: list[str]) -> int`: lee `pc/ajustes.local.json` (si no existe, lo crea desde el ejemplo, avisa que hay que poner la contraseña y sale con 1); `--sd X:` fuerza unidad; si no hay SD: mensaje "No encontré la SD GAMESTICK" y sale con 2 sin escribir nada; si hay: prepara, escanea, nombres únicos, playlist en `.sistema/playlists/Mis juegos.lpl`, portadas, cfg; imprime resumen (`N juegos`) y avisos; si `nombres_utf8` es falso, avisa por cada archivo con caracteres no ASCII.

`pc/retroarch-base.cfg` contiene exactamente estas claves (valores iniciales; la Task 7 puede ajustar `menu_driver`, `video_*` y el combo):

```
user_language = "3"
menu_driver = "ozone"
kiosk_mode_enable = "true"
kiosk_mode_password = "{contrasena}"
config_save_on_exit = "false"
system_directory = "/mnt/extended/bios"
savefile_directory = "/mnt/extended/partidas"
savestate_directory = "/mnt/extended/partidas"
playlist_directory = "/mnt/extended/.sistema/playlists"
thumbnails_directory = "/mnt/extended/.sistema/thumbnails"
rgui_config_directory = "/mnt/extended/config/juegos"
menu_thumbnails = "3"
content_show_history = "false"
content_show_favorites = "false"
content_show_images = "false"
content_show_music = "false"
content_show_video = "false"
content_show_netplay = "false"
content_show_add = "false"
content_show_explore = "false"
input_max_users = "2"
input_menu_toggle_gamepad_combo = "4"
```

- [ ] **Step 1: Escribir `pc/tests/test_sd.py`:**
  - `test_sin_sd_no_escribe_nada`: con ajustes válidos y `buscar_sd` simulado devolviendo `None` → `main` devuelve `2`; el directorio temporal que haría de SD sigue vacío.
  - `test_preparar_sd_crea_estructura_y_respeta_leeme`: con un `LEEME.txt` previo con texto `"mio"`, después de `preparar_sd` sigue diciendo `"mio"` y existen todas las carpetas.
  - `test_portadas_copiadas_y_huerfanas_borradas`: portada `portadas/snes/Tom & Jerry.png` → existe `.sistema/thumbnails/Mis juegos/Named_Boxarts/Tom _ Jerry.png`; un PNG viejo `Viejo.png` en esa carpeta desaparece; aviso de juego sin portada para un segundo juego.
  - `test_borrar_juego_lo_quita_de_lista_y_miniatura`: correr `main`, borrar la ROM y su portada, correr `main` otra vez → la lista no lo contiene y su miniatura no existe.
  - `test_cfg_con_contrasena_y_lf`: `.sistema/gamestick.cfg` contiene `kiosk_mode_password = "1234"` y no contiene `\r\n` ni `{contrasena}`.
- [ ] **Step 2:** `py -m unittest discover -s pc/tests -v` → los nuevos FAIL.
- [ ] **Step 3:** Implementar; `Actualizar GameStick.bat` corre `py "%~dp0pc\gamestick.py" %*` y termina con `pause`.
- [ ] **Step 4:** `py -m unittest discover -s pc/tests -v` → todos `ok`.
- [ ] **Step 5: Commit.**

### Task 7: Grabado y prueba completa en el televisor (con el usuario)

**Files:**
- Modify: `pc/retroarch-base.cfg` (solo si hay que ajustar), `docs/gstickos-internals.md` (resultados)

- [ ] **Step 1:** Confirmar con el usuario antes de borrar la SD; el usuario graba `local/gamestick.img` con Win32 Disk Imager.
- [ ] **Step 2: Verificar en Windows:** al volver a poner la SD aparece **solo** la unidad `GAMESTICK`, sin ningún aviso de formatear. `Get-Volume | ? FileSystemLabel -eq GAMESTICK` → FAT32, tamaño ≥ 48 GB.
- [ ] **Step 3:** Copiar `local/bios-respaldo/*` a `GAMESTICK:\bios\`; el usuario pone 3 juegos de prueba (uno con acento o `&` en el nombre, dos consolas distintas) con portadas; crear `pc/ajustes.local.json` con la contraseña del usuario; doble clic en `Actualizar GameStick.bat` → informa `3 juegos` sin avisos.
- [ ] **Step 4: Verificar en el televisor** (checklist con el usuario): arranca solo; "Mis juegos" está a la vista al arrancar o a lo sumo a un botón (si RetroArch no permite abrir directo en la lista, anotarlo como límite y elegir el tema/opción que la deje más a mano); se ven las 3 portadas; los 3 juegos abren; jugador 2 responde en un juego de 2 jugadores; Start+Select vuelve al menú; configuración y explorador no aparecen; con la contraseña se desbloquean; una partida guardada aparece en `GAMESTICK:\partidas\` en la PC.
- [ ] **Step 5:** Desenchufar el stick en medio de un juego, reenchufar: arranca y la lista sigue. En la PC, `chkdsk G: /scan` (letra de `GAMESTICK`) sin errores graves.
- [ ] **Step 6:** Anotar resultados y ajustes en `docs/gstickos-internals.md`; actualizar `README.md` con "cómo agregar un juego" en 5 pasos. **Commit.**
