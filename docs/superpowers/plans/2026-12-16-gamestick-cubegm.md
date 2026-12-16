# GameStick sobre CubeGM: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que "Actualizar GameStick.bat" deje en la SD con CubeGM solo los juegos de la biblioteca, con portadas, y respalde las partidas.

**Architecture:** el código se reparte en tres lugares:
- `pc/gamestick.py` corre en Windows y genera `.generado/cubegm/`: los gamelist, `root.dat`, las portadas y `juegos.tsv`.
- `pc/cubegm.py` corre dentro de Ubuntu y aplica eso a la FAT32 montada.
- `imagen/con_sd.sh` monta la SD prestada por NBD (offset 32256) y llama a `cubegm.py`.

**Tech Stack:** Python 3 (solo biblioteca estándar), bash, PowerShell 5.1, WSL Ubuntu, NBD.

**Spec:** `docs/superpowers/specs/2026-12-16-gamestick-cubegm-design.md`

## Global Constraints

- **Formatos:**
  - Cada gamelist es UTF-8 con BOM y usa CRLF.
  - Los `fileinfo.00N` de `root.dat` usan LF y tienen 6 columnas separadas por tabulaciones.
  - Los ids van con 5 dígitos y dos espacios: `00001  Nombre`.
- **Montaje:** offset 32256, `-t vfat -o utf8`. Nunca se escribe fuera de `roms/` ni en `cubegm/`, salvo al restaurar partidas.
- **Textos:** al usuario se le habla en castellano rioplatense. Nunca se imprime la contraseña de `ajustes.json`.
- **Códigos de salida de `con_sd.sh`:**
  - 2: la SD no tiene CubeGM.
  - 3: errores en la SD.
  - 5 y 6: como hasta ahora.

## Review Focus

- **Nombres con acentos, espacios o caracteres chinos (de fábrica):** hay que borrarlos y copiarlos sin errores. Para eso se monta con `utf8`.
- **Un juego que ya está en la SD sin cambios:** no se vuelve a copiar. FAT guarda la fecha con 2 s de precisión.
- **Un `.cue` cuyos `.bin` no están:** genera un aviso y el juego no entra en la lista.
- **Una biblioteca vacía:** pide confirmación antes de borrar todos los juegos de la SD, igual que hoy.
- **Una SD sin CubeGM (vacía o con GStickOS):** Actualizar sale con el código 2 sin escribir nada.

---

### Task 1: generador CubeGM (`pc/gamestick.py`, `pc/consolas.json`)

**Interfaces — Produces:**
- `generar(biblioteca: Path, consolas_json: Path) -> tuple[int, list[str]]`.
- Escribe `ruta_generado(biblioteca) = biblioteca.parent/.generado/cubegm`.
- `consolas.json`: `{"orden": [carpetas de fábrica en orden de root.dat], "consolas": {id: {nombre, carpeta, extensiones, video_id, game_type, timer}}}`.

- [ ] Tests en `pc/tests/test_generar.py`, que reemplazan a los de RetroArch:
  - gamelist de psx con BOM, CRLF y campos en orden, para `Crash.cue` + `Crash.bin`;
  - el `.bin` del `.cue` va en `juegos.tsv` pero no en la lista;
  - `root.dat` con 3 fileinfo, cuarta columna igual al nombre y nombre en mayúsculas;
  - carpetas de fábrica sin juegos con un gamelist vacío;
  - portada copiada a `roms/psx/images/Crash.png`;
  - `ngp` va a `ngpc`;
  - una carpeta desconocida vacía no da aviso y con archivos sí;
  - `_leer_ajustes` acepta un JSON sin contraseña.
- [ ] Verlos fallar: `py -m unittest discover -s pc/tests`.
- [ ] Implementar. Quitar la lista de RetroArch, el cfg y la contraseña.
- [ ] Verlos pasar y hacer commit.

### Task 2: sincronizador (`pc/cubegm.py`)

**Interfaces — Produces:**
- `sincronizar(sd: Path, biblioteca: Path, generado: Path) -> None`.
- `respaldar(sd, biblioteca) -> None`.
- `restaurar(sd, biblioteca) -> None`.
- `revisar(sd) -> dict`.
- CLI: `python3 cubegm.py {sincronizar|respaldar|restaurar|revisar} ...`. Sale con el código 2 si no existe `cubegm/rkgame`.

- [ ] Tests en `pc/tests/test_cubegm.py`, con una SD falsa en una carpeta temporal:
  - borra las ROMs de fábrica y conserva `gamelist.xml` e `images/` reemplazados;
  - copia las ROMs de `juegos.tsv`;
  - no recopia si tamaño y fecha coinciden (±2 s);
  - respalda `cubegm/saves` y `states` en `partidas/` con historial;
  - restaurar las devuelve;
  - una SD sin `rkgame` da el código 2 sin tocar nada;
  - `revisar` cuenta las líneas de `root.dat`.
- [ ] Verlos fallar, implementar, verlos pasar y hacer commit.

### Task 3: SD real por NBD (`imagen/con_sd.sh`, `imagen/test_con_sd.sh`)

- [ ] Cambiar las pruebas de `test_con_sd.sh` (una imagen FAT32 con `mkfs.vfat` en el offset 32256 y `cubegm/rkgame`) para cubrir:
  - actualizar deja `roms/psx/Crash.cue`;
  - revisar dice `CUBEGM=SI` y `JUEGOS=1`;
  - una tarjeta sin CubeGM devuelve 2;
  - reinstalar con una imagen `.gz` de prueba conserva las partidas.
- [ ] Verlas fallar, implementar `montar_sd`/`desmontar_sd` y las acciones, verlas pasar y hacer commit.

### Task 4: lanzador, limpieza y documentación

- [ ] `pc/gamestick.ps1`:
  - Reinstalar usa la imagen de fábrica `.gz`;
  - sin `$ImagenWsl` ni la copia de `gamestick.img`;
  - los textos dicen CubeGM.
- [ ] Actualizar los tests de PowerShell.
- [ ] Borrar `imagen/{armar,instalar,inspeccionar,sincronizar,respaldar,comun}.sh`, `test_armar.sh`, `test_sd.sh` y `pc/retroarch-base.cfg`.
- [ ] Actualizar `pc/LEEME.txt` y `README.md`.
- [ ] Correr todas las suites y hacer commit.

### Task 5: prueba real (con el usuario)

- [ ] Correr Actualizar con la SD real y el televisor: aparece solo Crash, con su portada, y abre.
- [ ] Si `.cue` no abre, apuntar al `.bin`, que es una línea del generador con su test, y repetir.
