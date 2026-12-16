# GameStick OS: diseño

Fecha: 2026-12-16
Estado: borrador para aprobar

## Para qué es

Una consola retro propia y curada sobre el Game Stick Lite 4K. Se enchufa al televisor, arranca sola en un menú con **solo los juegos elegidos**, con configuración y portadas propias, y cualquiera en casa la puede usar con los joysticks inalámbricos sin tocar nada más. Todo (sistema, juegos, portadas, configuración, partidas guardadas) vive en una microSD Kingston Canvas Select Plus de 64 GB, y se administra sacando la SD y poniéndola en la PC con Windows.

## Situación actual

- Stick: Game Stick Lite 4K (familia SEGAM-M8), SoC HiSilicon Hi3798MV100, salida HDMI, un único puerto USB, ocupado por el receptor 2.4G de los dos joysticks.
- El sistema original vivía en la SD original, que se formateó desde Windows. El stick ahora muestra "Please insert TF card" porque no encuentra un sistema arrancable en la SD.
- La SD de 64 GB tiene hoy un pack de RetroArch para Android TV (`D:\RETROARCH ANDROID TV AB`): el `.apk` no sirve (el stick no es Android), pero las BIOS de `system/` (23 MB) sí.
- Windows ve la SD de 52,4 GB brutos (102.398.310 sectores). Una Kingston de 64 GB original ronda 62 GB: posible tarjeta falsificada.
- La PC tiene WSL2 con Ubuntu, que permite armar y modificar imágenes de disco sin tocar la SD.

## Objetivos

1. El stick arranca directo en el menú de RetroArch, en la lista de juegos curada, sin intervención.
2. Solo aparecen los juegos que el usuario eligió, cada uno con su portada propia.
3. Los dos joysticks funcionan como jugador 1 y 2 sin configurar nada en el televisor.
4. Para agregar, quitar o cambiar un juego o su portada: sacar la SD, ponerla en la PC, cambiar archivos en una carpeta, correr un script, volver a poner la SD. Sin wifi, hub ni comandos en el stick.
5. Las partidas guardadas y la configuración quedan en la SD y se pueden respaldar desde la PC.

## No objetivos

- Menú propio con interfaz gráfica nueva (se descartó: se usa el menú de RetroArch).
- Escribir un sistema operativo desde cero (kernel, drivers, RetroArch compilado para el chip): lo resuelve GStickOS.
- Wifi, red, actualizaciones online, logros, juego en red.
- Volver al firmware original del fabricante.
- Proveer ROMs o BIOS: el usuario pone los suyos.

## Anti-objetivos (sería un fracaso aunque "funcione")

- Que haya que usar SSH, wifi o un hub para cargar juegos.
- Que al prender aparezca el menú completo de RetroArch con explorador de archivos en vez de los juegos.
- Que un cambio en la PC rompa el arranque del stick (el script nunca toca la zona del sistema).
- Que las ROMs o BIOS terminen dentro del repositorio git.

## Restricciones

- Hardware fijo: Hi3798MV100, RAM limitada (GStickOS habla de 256 MB; otras fuentes de 1 GB), GPU Mali-450. Sistemas pesados (PSP, N64, Saturn) pueden andar mal; eso no lo arregla este proyecto.
- Un solo USB, ocupado por el receptor.
- GStickOS v1.0.1 no documenta licencia más allá de "All rights reserved" con código público: el uso es personal; no se redistribuye la imagen modificada.
- Hay varias revisiones del stick; no está garantizado que GStickOS arranque en esta.
- FAT32: archivos de hasta 4 GB, nombres sin `\ / : * ? " < > |`.
- El kernel de GStickOS es viejo (HiSTB, 2015 aprox.): FAT32 (vfat) está soportado; exFAT probablemente no, por eso FAT32.

## Enfoques considerados

| | Enfoque | A favor | En contra |
|---|---|---|---|
| **1 (elegido)** | GStickOS con la zona de datos repartida como FAT32, administrada desde la PC con un script | Todo en la SD; sin hardware extra; se maneja como un pendrive | Hay que modificar el arranque de GStickOS; límite de 4 GB por archivo |
| 2 | GStickOS sin cambios, archivos por wifi/SSH | No se toca la imagen | Hub + adaptador wifi RTL8188EU; stick prendido y en red para cada cambio |
| 3 | GStickOS sin cambios, juegos en pendrive por hub | Lo más simple | Los juegos no quedan en la SD; hub obligatorio |

También se descartó restaurar la imagen original del fabricante (no trae RetroArch ni permite curar el menú) y construir un Linux propio desde el SDK de HiSilicon (rehace lo que GStickOS ya resolvió).

**Por qué 1:** es el único que cumple "todo en la SD" y "se maneja desde la PC" sin hardware extra.

## Diseño

### Etapa 0: prueba de hardware (sin modificar nada)

1. Respaldar las BIOS de `D:\RETROARCH ANDROID TV AB\system` a una carpeta local fuera de git.
2. Probar la capacidad real de la SD (H2testw o equivalente). Si es falsa, conseguir otra antes de seguir.
3. Grabar `GStickOS-1.0.1` tal cual en la SD.
4. Confirmar en el televisor: arranca en RetroArch, imagen correcta por HDMI, los dos joysticks responden.

Si no arranca, se frena y se rediseña (otra revisión del stick, otra versión de GStickOS o la imagen original como base).

### Etapa 1: imagen modificada

Se trabaja sobre una copia del `.img` de GStickOS dentro de WSL (dispositivo loop), nunca sobre la SD directamente hasta grabar.

Distribución final de la SD:

| Zona | Contenido | Formato | Quién la toca |
|---|---|---|---|
| Arranque + kernel | Lo de GStickOS, sin cambios | crudo | nadie |
| Sistema | rootfs de GStickOS con RetroArch y núcleos | ext4/ext3, como viene | solo el armado de la imagen |
| **Datos** (`GAMESTICK`) | Todo lo del usuario, resto de la tarjeta | **FAT32** | el usuario desde Windows |

Cambios a GStickOS:
- La partición grande de datos (hoy ext4 en `/mnt/extended`, `mmcblk0p5`) pasa a FAT32 con etiqueta `GAMESTICK` y se monta en el mismo punto, para no romper rutas de GStickOS.
- Se agranda para ocupar el resto de la tarjeta al crearla (no hace falta `resize2fs` por SSH).
- RetroArch se configura para leer y escribir todo lo del usuario en esa partición (ver abajo).
- Si GStickOS guarda algo propio en `/mnt/extended`, se mueve al sistema o se recrea en FAT32 en el primer arranque.

### Contenido de la partición de datos (lo que ve el usuario en Windows)

```
GAMESTICK (E:)
├── LEEME.txt               instrucciones cortas
├── juegos/
│   ├── snes/               ROMs, una carpeta por consola
│   ├── megadrive/
│   └── ...
├── portadas/
│   ├── snes/               imagen PNG con el mismo nombre que la ROM
│   └── ...
├── bios/                   BIOS (las respaldadas en la etapa 0)
├── config/
│   ├── retroarch.cfg       configuración base (generada, editable)
│   └── juegos/             ajustes por juego o por núcleo
├── partidas/               saves y savestates (los escribe el stick)
└── .sistema/               listas y portadas generadas por el script (no tocar)
```

### Configuración de RetroArch

- Menú en castellano, arranca en la lista de juegos curada (no en el menú principal ni en el explorador de archivos).
- **Una sola lista, "Mis juegos"**, con los juegos de todas las consolas mezclados y ordenados por nombre (decisión del usuario). Cada entrada lleva su propio núcleo, así que no se pregunta con qué núcleo abrir.
- Portadas visibles en la lista (miniaturas tipo "boxart").
- **Menú bloqueado con contraseña** (modo kiosco de RetroArch, decisión del usuario): se ocultan configuración, explorador de archivos y opciones que puedan romper algo. Con la contraseña se desbloquea desde el propio menú. La contraseña se define en un archivo de configuración del repositorio y el script la escribe en la SD.
- Joysticks: el par 2.4G mapeado como jugador 1 y 2, con un combo para volver al menú desde un juego.
- Directorios de sistema (BIOS), saves, savestates y configuración apuntando a la partición de datos.
- Resolución de salida: la que mejor rinda en el stick (probablemente 720p o 1080p), elegida en la etapa 0.

### Script de la PC (en este repositorio)

Un script (Python, con un `.bat` para doble clic) que se corre con la SD puesta en la PC:

1. Encuentra la SD por la etiqueta `GAMESTICK` (no por letra de unidad).
2. Recorre `juegos/<consola>/` y arma **una sola** lista de RetroArch (`Mis juegos.lpl`) con la ruta que el stick verá, el núcleo de cada consola y el nombre a mostrar. Las carpetas por consola siguen existiendo en la SD solo para saber qué núcleo usar; en el televisor no se ven. Si dos juegos de consolas distintas tienen el mismo nombre, al segundo se le agrega la consola entre paréntesis.
3. Copia cada portada de `portadas/<consola>/` a donde RetroArch la busca para esa lista, con el nombre exacto que RetroArch espera (reemplazando los caracteres que RetroArch cambia, como `&`, `*`, `/`, `:`, `` ` ``, `<`, `>`, `?`, `\`, `|`).
4. Avisa de juegos sin portada, portadas sin juego y consolas sin núcleo asignado.
5. Nunca escribe fuera de la partición `GAMESTICK`.

La tabla consola → carpeta → núcleo → extensiones vive en un archivo de configuración del repositorio, editable.

### Repositorio

- Scripts para armar la imagen (corren en WSL) y el script de la PC.
- La imagen de GStickOS, las ROMs y las BIOS **no** se guardan en git (`.gitignore`).

## Decisiones tomadas por Claude (a revisar)

- FAT32 en vez de exFAT, por el kernel viejo.
- Script de la PC en Python 3.12 (ya instalado, solo biblioteca estándar), lanzado con doble clic desde un `.bat`; armado de la imagen en WSL.
- Partidas guardadas en la SD, dentro de la partición de datos, para poder respaldarlas.
- Portadas en PNG con el mismo nombre que la ROM.
- Menú de RetroArch en castellano.

## Lo que queda para quien lo construya

- Detalles internos de GStickOS: dónde monta cada partición, qué script lanza RetroArch, dónde está su `retroarch.cfg` y qué núcleos trae. Se averiguan abriendo la imagen.
- El núcleo concreto por consola, según los que traiga GStickOS y lo que rinda en el stick.
- El tema del menú de RetroArch (Ozone, XMB, etc.) que mejor muestre las portadas en el televisor.
- El combo de botones para salir de un juego.
