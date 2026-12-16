# GameStick

Sistema para el Game Stick Lite 4K: arranca desde la microSD directo en RetroArch, con una sola lista "Mis juegos" (solo los juegos elegidos, con portadas propias) y el menú bloqueado con contraseña. Base: [GStickOS](https://github.com/lucamot/GStickOS) 1.0.1.

La SD no se puede leer desde Windows (el chip del stick necesita su cargador justo donde Windows busca las particiones), así que la colección vive en la PC y un script la copia a la SD usando el Ubuntu (WSL) de la PC.

## Carpetas

- `C:\GameStick\biblioteca`: tu colección (copia maestra). Ver `LEEME.txt` adentro.
- `C:\GameStick\imagen\gamestick.img`: el sistema para grabar en la SD.
- `C:\GameStick\respaldo`: GStickOS original y las BIOS que había en la SD.
- `C:\GameStick\ajustes.json`: tu contraseña del menú y dónde está la biblioteca (fuera de OneDrive y de git).
- `C:\GameStick\biblioteca\partidas-anteriores`: versiones anteriores de tus partidas, por si una se arruina.

## Agregar o quitar juegos

1. ROM en `C:\GameStick\biblioteca\juegos\<consola>\`, portada PNG con el mismo nombre en `portadas\<consola>\`.
2. Poné la SD en la PC. **Windows va a ofrecer formatearla: tocá Cancelar.**
3. Doble clic en `Actualizar GameStick.bat` y aceptá el permiso de administrador.
4. Cuando diga "Ya podés sacar la SD", ponela en el stick.

Las consolas disponibles (nombre de carpeta → consola) están en `pc\consolas.json`.

## Si Windows no deja escribir en la SD

Seguridad de Windows tiene activado el "Acceso controlado a carpetas", que bloquea escrituras directas a discos. Para que Actualizar y Reinstalar funcionen, `python.exe` tiene que estar en sus aplicaciones permitidas (Protección contra virus y amenazas → Administrar la protección contra ransomware → Permitir una aplicación). Si Python se actualiza y cambia de carpeta, hay que volver a permitirlo.

## Si la SD se formateó o es nueva

Doble clic en `Reinstalar GameStick.bat`: graba el sistema (borra la SD, pide escribir `SI`) y copia tu biblioteca y tus partidas respaldadas.

## Desarrollo

- Tests de la PC: `py -m unittest discover -s pc/tests` y `powershell -File pc\tests\test_gamestick_ps1.ps1`
- Tests de imagen y SD (Ubuntu, como root): `imagen/test_armar.sh`, `imagen/test_sd.sh`, `imagen/test_con_sd.sh`
- La SD llega a Ubuntu prestada por Windows (NBD), porque WSL no puede usar el lector de tarjetas: ver [docs/gstickos-internals.md](docs/gstickos-internals.md).
- Diseño: [docs/superpowers/specs/2026-12-16-gamestick-os-design.md](docs/superpowers/specs/2026-12-16-gamestick-os-design.md)
- Plan: [docs/superpowers/plans/2026-12-16-gamestick-os.md](docs/superpowers/plans/2026-12-16-gamestick-os.md)
- Cómo es GStickOS por dentro: [docs/gstickos-internals.md](docs/gstickos-internals.md)
