# GameStick OS: diseño

Fecha: 2026-12-16
Estado: aprobado (revisión 2: SD administrada desde el Ubuntu de la PC)

## Para qué es

Una consola retro propia y curada sobre el Game Stick Lite 4K. Se enchufa al televisor, arranca sola en RetroArch con **una sola lista, "Mis juegos"**, con solo los juegos elegidos, portadas propias y el menú bloqueado con contraseña, y cualquiera en casa la usa con los joysticks inalámbricos sin tocar nada más. Todo (sistema, juegos, portadas, configuración, partidas) vive en la microSD Kingston de 64 GB. La copia maestra de la colección vive en la PC con Windows, y un script la pasa a la SD.

## Situación actual

- Stick: Game Stick Lite 4K (familia SEGAM-M8), SoC HiSilicon Hi3798MV100, 256 MB de RAM según GStickOS, un único USB ocupado por el receptor 2.4G de los dos joysticks.
- El sistema original vivía en la SD original, que se formateó desde Windows. El stick muestra "Please insert TF card".
- La SD de 64 GB tenía un pack de RetroArch para Android TV; las BIOS ya están respaldadas en `local/bios-respaldo`.
- Windows ve la SD de 52,4 GB brutos y escribe a ~5 MB/s: se está verificando que no sea falsa.
- La PC tiene WSL2 con Ubuntu y Python 3.12.

## Hallazgos que condicionan el diseño (Task 3)

- **La SD no tiene tabla de particiones ni puede tenerla.** El sector 0 es el cargador de arranque de HiSilicon, y su tabla de registros de memoria ocupa justo la zona de la tabla de particiones MBR. Las particiones las define el propio cargador: `blkdevparts=mmcblk0:1M(boot),1M(bootar),8M(kernel),128M(rootfs),-(free)`.
- Consecuencia: **Windows nunca puede leer la SD**; la ve como disco sin formato y ofrece formatearla. Pasa con GStickOS y con el sistema de fábrica.
- `mmcblk0p5` (desde el MiB 138 hasta el final) es ext3, se monta en `/mnt/extended` y contiene RetroArch (`retroarch/`, `retroarch_angle`) y los módulos del kernel. RetroArch lo lanza `/usr/bin/retroarch_starter.sh` (en la rootfs) con `-c /root/.config/retroarch/retroarch.cfg`.
- El kernel (4.4.35) no tiene modo "pendrive" (USB gadget): el stick no puede presentarse como unidad USB a la PC.

## Objetivos

1. El stick arranca directo en RetroArch con la lista "Mis juegos" a la vista, sin intervención.
2. Solo aparecen los juegos elegidos, cada uno con su portada.
3. Los dos joysticks funcionan como jugador 1 y 2.
4. Para cambiar la colección: poner la SD en la PC, **cancelar el aviso de formatear de Windows**, doble clic en `Actualizar GameStick.bat`, volver a poner la SD en el stick. Sin comprar nada.
5. Las partidas y los ajustes por juego quedan en la SD y se respaldan en la PC en cada actualización.
6. Si la SD se formatea por error o se reemplaza, `Reinstalar GameStick.bat` la deja como estaba (sistema + colección + partidas respaldadas).

## No objetivos

- Que Windows muestre la SD en el Explorador (imposible, ver hallazgos).
- Menú propio, sistema desde cero, wifi, red, logros, firmware de fábrica.
- Comprar hardware (hub, adaptador wifi).
- Proveer ROMs o BIOS.

## Anti-objetivos

- Que el script escriba en un disco que no sea la SD del stick.
- Que actualizar pueda perder partidas guardadas.
- Que al prender aparezca el menú completo de RetroArch con explorador de archivos.
- Que ROMs, BIOS o la contraseña terminen en git o en OneDrive.

## Restricciones

- Hardware fijo; sistemas pesados pueden andar mal.
- GStickOS v1.0.1, uso personal: no se redistribuye la imagen modificada.
- Acceso a la SD desde Ubuntu requiere permisos de administrador en Windows en cada actualización.
- La copia a la SD va a ~5 MB/s.

## Enfoques considerados

| | Enfoque | A favor | En contra |
|---|---|---|---|
| 1 | Zona de datos FAT32 visible en Windows | Se maneja como pendrive | **Imposible**: la SD no puede tener tabla de particiones |
| **2 (elegido)** | SD tal como la arma GStickOS, escrita desde el Ubuntu de la PC | Sin comprar nada; juegos en la SD | Aviso de formatear de Windows en cada inserción; pide administrador |
| 3 | Wifi + hub | La SD nunca sale del stick | Hay que comprar hub y adaptador (descartado por el usuario) |
| 4 | Pendrive + hub | Pendrive normal en Windows | Hay que comprar hub; juegos fuera de la SD |

## Diseño

### Biblioteca en la PC (copia maestra)

Carpeta configurable en `pc/ajustes.local.json` (`"biblioteca"`), por defecto `C:\GameStick\biblioteca`, **fuera de OneDrive**:

```
C:\GameStick\biblioteca
├── juegos\<consola>\       ROMs
├── portadas\<consola>\     PNG con el mismo nombre que la ROM
├── bios\
├── config\mis-ajustes.cfg  ajustes propios de RetroArch (opcional)
├── config\juegos\          respaldo de ajustes por juego (lo trae el script desde la SD)
└── partidas\               respaldo de partidas (lo trae el script desde la SD)
```

### En la SD (partición ext3 de datos, montada en el stick en `/mnt/extended`)

Lo de GStickOS queda igual. Lo nuestro va en `/mnt/extended/gamestick/`:

```
gamestick/
├── juegos/<consola>/       copia de la biblioteca
├── bios/
├── partidas/               las escribe el stick
├── config/juegos/          ajustes por juego (los escribe el stick)
├── config/mis-ajustes.cfg
└── sistema/
    ├── gamestick.cfg       generado: rutas, idioma, kiosco, contraseña
    ├── playlists/Mis juegos.lpl
    └── thumbnails/Mis juegos/Named_Boxarts/*.png
```

La partición de datos lleva la etiqueta ext `GAMESTICK` y se agranda hasta el final de la tarjeta al instalar.

### Cambios a GStickOS (imagen modificada)

- `retroarch_starter.sh` agrega `--appendconfig` con `gamestick/sistema/gamestick.cfg` y `gamestick/config/mis-ajustes.cfg`, solo los que existan.
- Etiqueta `GAMESTICK` en la partición de datos.
- Nada más: cargador, kernel y particiones quedan como en GStickOS.

### Configuración de RetroArch (`gamestick.cfg`)

- Castellano; una sola lista "Mis juegos" con portadas; cada entrada con su núcleo.
- Modo kiosco con la contraseña de `ajustes.local.json`.
- `config_save_on_exit = "false"`: lo que se cambie en el televisor se pierde al apagar; los ajustes generales se cambian desde la PC. Los ajustes por juego que se guarden en el televisor sí quedan.
- BIOS, partidas, listas, miniaturas y ajustes por juego apuntando a `gamestick/`.
- Dos jugadores, combo Start+Select para volver al menú.

### Actualizar (`Actualizar GameStick.bat`)

1. Pide administrador.
2. Busca la SD: único disco USB extraíble de entre 8 y 256 GB. Si hay cero o más de uno, se detiene sin tocar nada.
3. Genera en la PC lista, miniaturas y `gamestick.cfg` desde la biblioteca, y avisa de juegos sin portada, portadas sin juego, extensiones no válidas y nombres repetidos.
4. Conecta la SD al Ubuntu (`wsl --mount --bare`; si el lector no lo admite, usbipd-win), verifica que en el MiB 138 haya un ext3 con etiqueta `GAMESTICK` (si no, se detiene sin escribir) y lo monta.
5. Trae a la PC `partidas/` y `config/juegos/` (sin borrar nada en la PC).
6. Copia a la SD juegos, BIOS, `mis-ajustes.cfg` y lo generado, borrando en la SD lo que ya no está en la biblioteca (solo dentro de `juegos/`, `bios/` y `sistema/`).
7. Desmonta, desconecta y avisa que se puede sacar la SD.

### Reinstalar (`Reinstalar GameStick.bat`)

Igual que actualizar, pero antes graba la imagen modificada en la SD (pidiendo que se escriba `SI` tras mostrar el disco elegido), agranda la partición de datos y después copia también `partidas/` y `config/juegos/` desde la PC.

### Repositorio

- `imagen/`: scripts de Ubuntu (armar imagen, instalar en la SD, sincronizar).
- `pc/`: script de Python, configuración base, scripts de Windows.
- Imágenes, ROMs, BIOS y `ajustes.local.json` fuera de git.

## Decisiones tomadas por Claude (a revisar)

- Biblioteca en `C:\GameStick\biblioteca`, fuera de OneDrive.
- Copia maestra en la PC; la SD es una copia que se puede regenerar.
- Partidas y ajustes por juego: el stick manda; la PC solo los respalda (nunca los pisa al actualizar).
- La partición de datos sigue en ext3 (como GStickOS), solo agrandada.
- Script en Python 3.12 (solo biblioteca estándar) más scripts de Ubuntu en Bash.

## Lo que queda para quien lo construya

- Lista de núcleos y consolas según lo que trae GStickOS.
- Si `wsl --mount` funciona con este lector USB; si no, usbipd-win.
- Tema del menú, combo para salir y resolución, según la prueba en el televisor.
