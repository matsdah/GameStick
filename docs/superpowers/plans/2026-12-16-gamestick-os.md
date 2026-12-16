# GameStick OS: plan de implementación (revisión 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el Game Stick Lite 4K arranque desde la SD de 64 GB en un RetroArch bloqueado con una sola lista "Mis juegos" con portadas propias, con la colección administrada desde una carpeta de la PC y copiada a la SD por el Ubuntu (WSL) de la PC.

**Architecture:** Base GStickOS v1.0.1 sin cambios de particiones (la SD no puede tener tabla de particiones). Una imagen modificada solo etiqueta la partición de datos ext3 como `GAMESTICK` y hace que RetroArch cargue `gamestick/sistema/gamestick.cfg`. En Windows, Python genera lista, miniaturas y configuración desde `C:\GameStick\biblioteca`; un PowerShell elevado conecta la SD a WSL (`wsl --mount --bare`) y scripts Bash la instalan o sincronizan con rsync.

**Tech Stack:** Python 3.12 (solo biblioteca estándar, `unittest`); Bash + e2fsprogs + rsync en WSL Ubuntu como root (`wsl -d Ubuntu -u root`); PowerShell 5.1; RetroArch de GStickOS.

**Spec:** `docs/superpowers/specs/2026-12-16-gamestick-os-design.md`

## Global Constraints

- Particiones fijas por el cargador: datos (`mmcblk0p5`) desde el byte `144703488` (138 MiB) hasta el final, ext3, etiqueta `GAMESTICK`, montada en el stick en `/mnt/extended`.
- Todo lo nuestro en la SD vive bajo `/mnt/extended/gamestick/`: `juegos/<consola>/`, `bios/`, `partidas/`, `config/juegos/`, `config/mis-ajustes.cfg`, `sistema/{gamestick.cfg, playlists/, thumbnails/}`.
- Biblioteca en la PC: ruta en `pc/ajustes.local.json` clave `"biblioteca"`, por defecto `C:\GameStick\biblioteca`; carpetas `juegos/<consola>/`, `portadas/<consola>/`, `bios/`, `config/`, `config/juegos/`, `partidas/`, `LEEME.txt`. Lo generado va a `<biblioteca>\..\.generado\sistema\`.
- Lista única `Mis juegos.lpl`, `db_name` `"Mis juegos.lpl"`, miniaturas `thumbnails/Mis juegos/Named_Boxarts/<etiqueta saneada>.png`; saneado: cada carácter de `&*/:` `` ` `` `<>?\|` → `_`.
- Rutas de juegos en la lista: `/mnt/extended/gamestick/juegos/<consola>/<archivo>`.
- Nombres repetidos entre consolas: el segundo y siguientes (por id de consola alfabético) llevan ` (<nombre de consola>)`.
- `user_language = "3"`, kiosco con contraseña, `config_save_on_exit = "false"`.
- Archivos para el stick: UTF-8 sin BOM, LF.
- Elección de la SD: único disco con `BusType` USB y tamaño entre 8 GiB y 256 GiB; antes de escribir, el ext3 en el byte `144703488` debe tener etiqueta `GAMESTICK` (salvo al reinstalar, que exige escribir `SI`).
- Partidas y `config/juegos`: SD → PC sin borrar en la PC; PC → SD solo al reinstalar.
- `--delete` en la SD solo dentro de `gamestick/juegos`, `gamestick/bios`, `gamestick/sistema`.
- Nunca en git: `*.img`, `*.zip`, ROMs, BIOS, `local/`, `pc/ajustes.local.json`.

## Review Focus

1. **Elegir mal el disco** (dos USB conectados, un pendrive de 16 GB enchufado, la SD sin etiqueta). Esperado: no escribe nada y lo explica. Tests en Tasks 7 y 8.
2. **Actualizar no pierde partidas**, aunque la PC tenga una copia más vieja. Esperado: las del stick llegan a la PC y nunca se pisan en la SD. Test en Task 8.
3. **ROMs con acentos, ñ, `&`, apóstrofes, `.SFC`.** Esperado: aparecen, abren y muestran portada. Tests en Tasks 5 y 7; ext3 guarda los nombres en UTF-8 tal cual.
4. **SD formateada por Windows por error.** Esperado: `Reinstalar GameStick.bat` la deja funcionando con colección y partidas. Test en Task 8 (instalar sobre disco "formateado") y Task 10.
5. **Sacar la SD sin terminar o cortar a mitad de copia.** Esperado: la siguiente actualización completa lo que faltó; `sync` y desmontaje antes de avisar. Test en Task 8 (resincronizar es idempotente).

---

### Task 1: Repositorio y respaldo de BIOS (hecha)

Hecha: `.gitignore`, `README.md`, `pc/ajustes.example.json`, `local/bios-respaldo/` (141 archivos).

### Task 2: Prueba de hardware

**Files:** resultados en `docs/gstickos-internals.md` (sección "Prueba de hardware").

**Interfaces:**
- Produces: veredicto de la tarjeta; método para que WSL vea la SD (`wsl --mount` o usbipd-win); dispositivo de la SD en WSL; confirmación de que GStickOS arranca.

- [ ] **Step 1:** Esperar el resultado de `probar_sd.py`. **Pasa** con `RESULTADO: ... SIN ERRORES` y ≥ 48 GB. Si falla: frenar y avisar.
- [ ] **Step 2:** Borrar `D:\_prueba_capacidad`.
- [ ] **Step 3:** El usuario corre en PowerShell como administrador `wsl --mount \\.\PHYSICALDRIVE<n> --bare` (n = número de disco de la SD según `Get-Disk`). **Pasa** si `wsl -d Ubuntu -u root -- lsblk -b -o NAME,SIZE` muestra un disco de tamaño igual al de Windows. Si falla: pedir permiso para instalar usbipd-win (`winget install usbipd`) y repetir con `usbipd bind`/`attach --wsl`.
- [ ] **Step 4:** Confirmar con el usuario y grabar la imagen original: `dd if=/root/gs/GStickOS-1.0.1.img of=/dev/<sdX> bs=4M conv=fsync status=progress`. Desconectar (`wsl --unmount`, administrador).
- [ ] **Step 5:** El usuario prueba en el televisor. **Pasa** si arranca en RetroArch y ambos joysticks mueven el menú. Anotar resolución y versión de RetroArch.

### Task 3: Inspección de GStickOS

**Files:**
- Create: `imagen/inspeccionar.sh`, `docs/gstickos-internals.md`, `pc/consolas.json`

**Interfaces:**
- Consumes: `/root/gs/GStickOS-1.0.1.img`.
- Produces: `docs/gstickos-internals.md` con los hallazgos (cargador en el sector 0, `bootargs`, particiones, `S99init`, `retroarch_starter.sh`, ruta de núcleos y lista de `*_libretro.so`, `retroarch.cfg` base); `pc/consolas.json` con formato `{"core_dir": str, "nombres_utf8": true, "consolas": {id: {"nombre", "core", "extensiones"}}}`, una entrada por consola con núcleo presente.

- [ ] **Step 1:** `imagen/inspeccionar.sh <img>` monta de solo lectura rootfs (offset 10 MiB, 128 MiB) y datos (offset 138 MiB) en `/root/gs/w/`, imprime lo de arriba y desmonta siempre (trap EXIT).
- [ ] **Step 2: Verificar:** `wsl -d Ubuntu -u root -- bash imagen/inspeccionar.sh /root/gs/GStickOS-1.0.1.img` sale con 0 y después `losetup -a` no lista la imagen.
- [ ] **Step 3:** Escribir `docs/gstickos-internals.md` y `pc/consolas.json`.
- [ ] **Step 4: Commit.**

### Task 4: Imagen modificada

**Files:**
- Create: `imagen/armar.sh`, `imagen/test_armar.sh`

**Interfaces:**
- Produces: `armar.sh <base.img> <salida.img>`: copia de la base con (a) etiqueta ext `GAMESTICK` en la partición de datos (`e2label` sobre loop con offset `144703488`) y (b) `/usr/bin/retroarch_starter.sh` de la rootfs (offset `10485760`, tamaño `134217728`) reescrito para lanzar `/mnt/extended/retroarch_angle -c /root/.config/retroarch/retroarch.cfg` más `--appendconfig "<lista>"`, donde `<lista>` son, separados por `|`, los que existan de `/mnt/extended/gamestick/sistema/gamestick.cfg` y `/mnt/extended/gamestick/config/mis-ajustes.cfg` (si no existe ninguno, sin `--appendconfig`). Conserva el bucle de reinicio y el log del original.

- [ ] **Step 1: Escribir `imagen/test_armar.sh <base>`** que arma en `/root/gs/w/test.img` y verifica: `blkid -p -O 144703488` → `LABEL="GAMESTICK"`, `TYPE="ext3"`; los primeros 10485760 bytes idénticos a la base (`cmp -n`); el starter contiene `--appendconfig` y `sh -n` lo acepta; `e2fsck -fn` limpio en rootfs y datos.
- [ ] **Step 2:** Correrlo → falla (no existe `armar.sh`).
- [ ] **Step 3:** Implementar `armar.sh` (`set -euo pipefail`, trap que desmonta y libera loops).
- [ ] **Step 4:** Correrlo → todas las verificaciones `OK`, `losetup -a` vacío.
- [ ] **Step 5:** Generar `/root/gs/gamestick.img`. **Commit.**

### Task 5: Script de la PC, lista de juegos (hecha)

Hecha: `Consola`, `Juego`, `cargar_consolas`, `escanear_juegos`, `nombres_unicos`, `nombre_miniatura`, `armar_playlist`, `escribir_json` en `pc/gamestick.py`, tests en `pc/tests/test_lista.py`.

### Task 6: Script de la PC, portadas y configuración (hecha, la Task 7 la adapta)

Hecha con la SD como destino directo; la Task 7 la cambia a biblioteca + carpeta generada.

### Task 7: Script de la PC, generar desde la biblioteca

**Files:**
- Modify: `pc/gamestick.py`, `pc/retroarch-base.cfg`, `pc/LEEME.txt`, `pc/ajustes.example.json`, `pc/tests/test_lista.py`
- Delete: `pc/tests/test_sd.py`
- Create: `pc/tests/test_generar.py`

**Interfaces:**
- Consumes: Task 5.
- Produces (en `pc/gamestick.py`):
  - `armar_playlist(..., montaje: str = "/mnt/extended/gamestick")` (cambia el valor por defecto).
  - `ruta_generado(biblioteca: Path) -> Path` = `biblioteca.parent / ".generado" / "sistema"`.
  - `preparar_biblioteca(biblioteca: Path, consolas: dict[str, Consola]) -> None` (crea carpetas de la biblioteca y `LEEME.txt` si falta).
  - `sincronizar_portadas(juegos: list[Juego], biblioteca: Path, destino: Path) -> list[str]` (destino = carpeta `Named_Boxarts`).
  - `generar(biblioteca: Path, consolas_json: Path, contrasena: str, base_cfg: Path) -> tuple[int, list[str]]`: borra y recrea `ruta_generado(biblioteca)` con `playlists/Mis juegos.lpl`, `thumbnails/Mis juegos/Named_Boxarts/`, `gamestick.cfg`; devuelve cantidad de juegos y avisos.
  - `elegir_disco(discos: list[dict]) -> int | None`: recibe `Get-Disk | Select Number,BusType,Size` como lista de dicts; devuelve el `Number` del único con `BusType == "USB"` y `8*2**30 <= Size <= 256*2**30`, o `None`.
  - CLI: `gamestick.py generar [--ajustes P] [--consolas P]` → 0 ok / 1 ajustes inválidos; imprime resumen y avisos. `gamestick.py disco` lee JSON de stdin y imprime el número o sale con 3 y un mensaje si no hay uno solo.
- `pc/ajustes.example.json`: `{"contrasena_menu": "cambiame", "biblioteca": "C:\\GameStick\\biblioteca"}`.
- `pc/retroarch-base.cfg`: igual que antes pero con rutas bajo `/mnt/extended/gamestick/` (`bios`, `partidas` para saves y states, `sistema/playlists`, `sistema/thumbnails`, `config/juegos`).

- [ ] **Step 1: Escribir `pc/tests/test_generar.py`** y ajustar `test_playlist_formato` a `path == "/mnt/extended/gamestick/juegos/snes/Ñandú's Quest (Rev 1).sfc"`:
  - `test_generar_crea_lista_miniaturas_y_cfg`: biblioteca con 2 juegos y 1 portada → devuelve 2; existen la lista, la miniatura y `gamestick.cfg` con `kiosk_mode_password = "1234"`, `system_directory = "/mnt/extended/gamestick/bios"`, sin `\r\n`.
  - `test_generar_borra_lo_viejo`: generar, borrar ROM y portada, generar → la lista no la tiene y la miniatura no existe.
  - `test_portadas_avisos`: avisos de "Juego sin portada" y "Portada sin juego"; `Tom & Jerry.png` → `Tom _ Jerry.png`.
  - `test_preparar_biblioteca_respeta_leeme`.
  - `test_contrasena_sin_cambiar_sale_1_y_no_genera`.
  - `test_elegir_disco`: `[{Number:0,BusType:"NVMe",Size:1e12},{Number:1,BusType:"USB",Size:52428800000}]` → 1; con un segundo USB de 32 GB → `None`; USB de 4 GB solo → `None`; lista vacía → `None`.
- [ ] **Step 2:** `py -m unittest discover -s pc/tests -v` → los nuevos FAIL.
- [ ] **Step 3:** Implementar; borrar `buscar_sd`, `preparar_sd`, `escribir_cfg` viejo y `test_sd.py`.
- [ ] **Step 4:** `py -m unittest discover -s pc/tests -v` → todos `ok`.
- [ ] **Step 5: Commit.**

### Task 8: Scripts de Ubuntu: instalar y sincronizar

**Files:**
- Create: `imagen/comun.sh`, `imagen/instalar.sh`, `imagen/sincronizar.sh`, `imagen/test_sd.sh`

**Interfaces:**
- Consumes: `/root/gs/gamestick.img` (Task 4).
- Produces:
  - `comun.sh`: `OFFSET_DATOS=144703488`; `montar_datos <disp> <punto>` (loop con offset, falla si la etiqueta no es `GAMESTICK`); `desmontar_datos <punto>` (sync, umount, losetup -d).
  - `instalar.sh <disp> <imagen>`: exige dispositivo de bloque de tamaño entre `GS_MIN_BYTES` (por defecto 8 GiB) y 256 GiB; `dd` de la imagen con `conv=fsync`; `e2fsck -fy` y `resize2fs` de la partición de datos hasta el final; verifica la etiqueta.
  - `sincronizar.sh <disp> <biblioteca> <generado> [--restaurar]`: monta; crea la estructura `gamestick/`; `rsync -rt` SD→PC de `partidas/` y `config/juegos/` sin `--delete`; con `--restaurar`, PC→SD de esas dos sin `--delete`; `rsync -rt --delete` PC→SD de `juegos/`, `bios/` y `<generado>`→`sistema/`; copia o borra `config/mis-ajustes.cfg` según exista en la biblioteca; desmonta. Imprime `SINCRONIZADO` al final.
- [ ] **Step 1: Escribir `imagen/test_sd.sh`**, con una "tarjeta" de 3 GiB (archivo disperso + `losetup`) y `GS_MIN_BYTES=1073741824`:
  - instalar → la partición de datos ocupa hasta el final (bloques × tamaño de bloque ≥ tamaño − 138 MiB − 4 MiB) y los primeros 10 MiB son idénticos a la imagen.
  - instalar sobre una tarjeta "formateada" (`mkfs.vfat` sobre todo el dispositivo antes) → funciona igual.
  - sincronizar con biblioteca de 2 juegos, BIOS y `mis-ajustes.cfg` → están en la SD; una partida creada en la SD aparece en la PC; borrar un juego en la biblioteca y resincronizar → desaparece de la SD; la partida de la SD no se pisa con una copia distinta en la PC.
  - Nombre con `Ñandú's & Co.sfc` sobrevive ida y vuelta.
  - sincronizar sobre un dispositivo sin etiqueta `GAMESTICK` (loop en blanco) → sale ≠ 0 y el dispositivo sigue todo en cero.
  - sincronizar dos veces seguidas → la segunda no cambia nada (`rsync` sin transferencias de juegos).
- [ ] **Step 2:** `wsl -d Ubuntu -u root -- bash imagen/test_sd.sh /root/gs/gamestick.img` → falla.
- [ ] **Step 3:** Instalar `rsync` si falta (`apt-get install -y rsync`) e implementar los tres scripts.
- [ ] **Step 4:** El test → todas `OK`, `losetup -a` sin loops del test.
- [ ] **Step 5: Commit.**

### Task 9: Lanzadores de Windows

**Files:**
- Create: `pc/gamestick.ps1`, `Reinstalar GameStick.bat`
- Modify: `Actualizar GameStick.bat`, `README.md`

**Interfaces:**
- Consumes: CLI de Task 7, scripts de Task 8, método de conexión de Task 2.
- Produces: `gamestick.ps1 -Modo Actualizar|Reinstalar`:
  1. Si no es administrador, se relanza elevado (`Start-Process -Verb RunAs`) y termina.
  2. `py pc\gamestick.py generar` (sale si ≠ 0).
  3. `Get-Disk | Select Number,BusType,Size | ConvertTo-Json` → `py pc\gamestick.py disco` (sale si ≠ 0).
  4. Conecta el disco a WSL según Task 2 y encuentra `/dev/sdX` cuyo tamaño en bytes coincide con el de Windows (si no hay exactamente uno, desconecta y sale).
  5. Reinstalar: muestra disco y tamaño, exige escribir `SI`, copia `gamestick.img` a `/root/gs/` si falta y corre `instalar.sh`; luego `sincronizar.sh --restaurar`. Actualizar: `sincronizar.sh`.
  6. Desconecta siempre (también si falló) y termina con "Ya podés sacar la SD" o el error.
- `Actualizar GameStick.bat` / `Reinstalar GameStick.bat`: `powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc\gamestick.ps1" -Modo <modo>` y `pause`.

- [ ] **Step 1:** Implementar; `Invoke-ScriptAnalyzer` no está: verificar sintaxis con `[System.Management.Automation.Language.Parser]::ParseFile` → 0 errores.
- [ ] **Step 2: Verificar** sin SD conectada: `Actualizar GameStick.bat` termina con el mensaje de "no encontré la SD" y no llama a `wsl --mount` (revisar la salida).
- [ ] **Step 3:** `README.md`: cómo actualizar y reinstalar en pasos cortos, incluyendo "Cancelar" en el aviso de formatear. **Commit.**

### Task 10: Instalación real y prueba en el televisor (con el usuario)

- [ ] **Step 1:** Copiar BIOS de `local/bios-respaldo` a la biblioteca; el usuario pone 3 juegos de prueba (uno con acento o `&`, dos consolas) con portadas y su contraseña en `pc/ajustes.local.json`.
- [ ] **Step 2:** Doble clic en `Reinstalar GameStick.bat` → termina con "Ya podés sacar la SD".
- [ ] **Step 3: Verificar en el televisor:** arranca solo; "Mis juegos" a la vista o a un botón (si RetroArch no abre directo en la lista, anotarlo como límite); 3 portadas; los 3 juegos abren; jugador 2 responde; Start+Select vuelve al menú; configuración y explorador ocultos; la contraseña los desbloquea.
- [ ] **Step 4:** Guardar una partida, volver a la PC, `Actualizar GameStick.bat` → la partida aparece en `biblioteca\partidas`.
- [ ] **Step 5:** Ajustar `pc/retroarch-base.cfg` si hizo falta (tema, combo, resolución), anotar en `docs/gstickos-internals.md`. **Commit.**
