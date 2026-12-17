# GameStick

Herramienta para el Game Stick Lite 4K (placa M8-4LAYOUT-V1.1, chip HCSEMI A3101). El stick usa su sistema de fábrica (menú **CubeGM**). La herramienta deja en el menú **solo los juegos de tu biblioteca**, con tus portadas, y guarda tus partidas en la PC. Ese menú no tiene contraseña.

La SD no se puede abrir desde Windows: el sistema de fábrica deja mezclado a propósito el comienzo de la tarjeta, y Windows no ve sus carpetas. Por eso la colección vive en la PC y un script la copia a la SD usando el Ubuntu (WSL) de la PC. **Nunca formatees la SD desde Windows.**

## Carpetas

- `C:\GameStick\biblioteca`: tu colección (copia maestra). Ver `LEEME.txt` adentro.
- `C:\GameStick\respaldo\segam-16gb`: el sistema de fábrica del stick (`SEGAM_066_EM-V1.00-2024-04-18.img.gz`, de archive.org).
- `C:\GameStick\ajustes.json`: dónde está la biblioteca (fuera de OneDrive y de git).
- `C:\GameStick\biblioteca\partidas`: copia de tus partidas, que se trae del stick en cada actualización.
- `C:\GameStick\biblioteca\partidas-anteriores`: versiones anteriores de tus partidas, por si una se arruina.

## Agregar o quitar juegos

1. Poné la ROM en `C:\GameStick\biblioteca\juegos\<consola>\` y la portada PNG, con el mismo nombre, en `portadas\<consola>\`.
2. Poné la SD en la PC. **Si Windows ofrece formatearla, tocá Cancelar.**
3. Hacé doble clic en `Actualizar GameStick.bat` y aceptá el permiso de administrador.
4. Cuando diga "Ya podés sacar la SD", ponela en el stick.

Las consolas disponibles (nombre de carpeta → consola) están en `pc\consolas.json`.

Actualizar también escribe en `cubegm\fileinfo` la cantidad de juegos de cada consola (el original queda en `C:\GameStick\respaldo\interfaz\`). El menú igual muestra todas las consolas, tengan o no juegos (probado en la tele).

Actualizar deja el menú solo en Español (México): en `cubegm\setting.xml` la lista de idiomas queda con ese único idioma, y en `cubegm\UI_Res.cpd` los textos de los demás idiomas se reemplazan por los de Español (México), por si el menú cargara otro. Los originales quedan en `C:\GameStick\respaldo\interfaz\`.

## Fondo propio en la lista de juegos

Las imágenes de `C:\GameStick\biblioteca\fondo` (`fondo`, `consolas` y `panel`) pueden ser PNG, JPG, BMP o GIF: Actualizar las pasa a PNG en `.generado\cubegm\fondo` antes de llevarlas a la SD. Si hay dos con el mismo nombre, se usa el PNG.

Si ponés una imagen en `C:\GameStick\biblioteca\fondo\fondo.png` (PNG, ideal 1280 × 720; si tiene otra forma se recorta al centro), Actualizar la pone como fondo de la lista de juegos: reemplaza a los personajes, el panel de "Unknown", la franja blanca y las leyendas de abajo (también las que el menú repinta, por ejemplo en Favoritos). A la izquierda agrega un recuadro oscuro semitransparente para que se lean los nombres de los juegos. La portada sigue apareciendo arriba a la derecha. Borrá `fondo.png` para volver al fondo de fábrica.

## Fondo propio en la pantalla de consolas

`C:\GameStick\biblioteca\fondo\consolas.png` (mismo formato que `fondo.png`; puede ser la misma imagen copiada con ese nombre) reemplaza el fondo de la pantalla de selección de consolas, guardado en `cubegm\UI_Res.cpd`. Se mantienen la franja blanca de abajo, donde van los íconos de las consolas, el recuadro celeste que marca la consola elegida y la línea de abajo. También cambia la versión limpia de ese fondo, que probablemente usan las pantallas de Sistema. Borrá `consolas.png` para volver al de fábrica.

## Íconos propios de las consolas

Cada imagen de `C:\GameStick\biblioteca\iconos` con el nombre de una consola (`psx.png`, `gba.jpg`, …; PNG, JPG, BMP o GIF) reemplaza el ícono de esa consola en la pantalla de consolas: `Big/<consola>.raw` (227 × 227, el elegido) y `Small/<consola>.raw` (205 × 205) dentro de `cubegm\UI_Res.cpd`. Se recorta al centro y lo transparente queda negro. Las imágenes de más de 1000 píxeles se achican en Windows antes de pasarlas. Un nombre que no es de ninguna consola o una imagen que no se puede abrir solo genera un aviso: ese ícono queda como estaba y los demás se aplican. Borrá la imagen para volver al ícono de fábrica. Los nombres, en el orden de la pantalla: allgames, favorites, arcade, fbn, mame, atari2600, atari5200, atari7800, atarilynx, cps1, cps2, cps3, pcengine, nes, nesh, gb, sfc, snes, gbc, gba, genesis, gamegear, megadrive, ngpc, psx.

## Sonido de los botones

`cubegm\setting.xml` elige dos sonidos de botón (`effect0` y `effect1`, de fábrica los dos `Button1.wav`). En `C:\GameStick\biblioteca\sonidos`, `boton1.wav` reemplaza los dos y `boton2.wav`, si está, reemplaza el segundo; con un archivo `sin sonido.txt` los botones quedan en silencio. Actualizar reescribe cada WAV (PCM de 8, 16, 24 o 32 bits o flotante, cualquier cantidad de canales y Hz) como PCM 16 bits mono 22050 Hz con la cabecera fija de 44 bytes que lee el menú, lo copia a `cubegm\gs_boton1.wav` / `gs_boton2.wav` (o `gs_silencio.wav`) y cambia solo esos dos nombres en `setting.xml`. MP3 u otros formatos, WAV dañados y nombres que no son `boton1`/`boton2` dan un aviso y ese botón queda de fábrica; un sonido de más de 2 segundos se usa con aviso. Sin archivos vuelve a `Button1.wav` y se borran los `gs_*.wav`. La primera vez copia los sonidos que trae el stick a `sonidos\de fabrica`.

## Sin cantidad de juegos debajo de cada consola

Debajo de cada consola el menú mostraba "N JUEGOS": el número lo escribe `rkgame` (`sprintf("%d")` + `mui_outputxy_t` en tres lugares de `main_ui`) y la palabra es `<idioma>/GameNumber.raw` en `UI_Res.cpd` (104×32 ARGB). Actualizar deja `GameNumber.raw` transparente en todos los idiomas (`fondo.sin_palabra_juegos`) y cambia las tres llamadas por `nop` en `cubegm\rkgame` (`pc\programa.py`, archivo 0x13CF4, 0x1405C y 0x15EE8). Solo toca el programa si esos lugares tienen exactamente el código de fábrica (o ya están cambiados); el original queda en `C:\GameStick\respaldo\interfaz\rkgame`.

## Música del menú

`cubegm\setting.xml` tiene `<bgm file="" />` (de fábrica, sin música). El menú carga ese archivo entero en memoria y lo decodifica como MP3, en bucle, a 22050 Hz estéreo: tiene que ser MPEG-2 capa 3, 22050 Hz, estéreo (como el `Back_In_The_City.mp3` de fábrica). Actualizar toma la primera canción por nombre de `C:\GameStick\biblioteca\musica` (MP3, M4A, AAC, WMA, WAV o FLAC), la convierte en Windows con Media Foundation a un MP3 así de 80 kbps (`.generado\cubegm\musica\musica.mp3`), y en Ubuntu lo revisa, le saca la etiqueta ID3, lo copia a `cubegm\gs_musica.mp3` y lo elige en `setting.xml`. Si no se puede convertir, avisa y el menú queda sin música; sin canción vuelve a `file=""` y se borra `gs_musica.mp3` (y el `gs_musica.pcm` de una versión anterior que no sonaba). La primera vez copia la canción que trae el stick (`Back_In_The_City.mp3`, que no usa) a `musica\de fabrica`.

## Imagen propia en el panel

El panel de "Unknown", estrellas, "never" y "0" que aparece debajo de la portada está dibujado en la imagen de fondo del menú: no son datos del juego y no se pueden llenar. Si ponés una imagen en `C:\GameStick\biblioteca\fondo\panel.png`, Actualizar difumina ese panel y pone tu imagen encima, centrada y sin deformarse (ideal: PNG de unos 576 × 104). Se aplica al menú en Español y en Español Mexicano. La primera vez se guarda el original en `C:\GameStick\respaldo\interfaz\`; si borrás `panel.png`, el siguiente Actualizar deja el fondo de fábrica.

## Si Windows no deja escribir en la SD

Seguridad de Windows tiene activado el "Acceso controlado a carpetas", que bloquea escrituras directas a discos. Para que Actualizar y Reinstalar funcionen, `python.exe` tiene que estar entre las aplicaciones permitidas: Protección contra virus y amenazas → Administrar la protección contra ransomware → Permitir una aplicación. Si Python se actualiza y cambia de carpeta, hay que volver a permitirlo.

## Si la SD se formateó o es nueva

Hacé doble clic en `Reinstalar GameStick.bat`. Pide escribir `SI`, borra la SD y tarda alrededor de una hora. Graba el sistema de fábrica, copia tu biblioteca y devuelve tus partidas.

## Si Actualizar dice que la SD tiene un error

Pasa si el stick se apaga mientras guarda una partida: la FAT queda cortada y esa partida no se puede leer. Actualizar respalda las demás partidas y se frena sin escribir en la SD (código 9). Hacé doble clic en `Reparar GameStick.bat` (pide escribir `SI`):

1. Guarda en `C:\GameStick\respaldo\reparar-sd\<fecha>\` el arranque y las FATs de la SD (`tablas-fat.img`).
2. Respalda las partidas que se pueden leer.
3. Rescata las dañadas: copia, desde donde empieza cada una en la SD, tantos bytes como dice su tamaño (en `rescate\`).
4. Si `fsck.fat` encuentra daños de verdad, repara con `fsck.fat -a -w -f` (las cadenas sueltas quedan en `recuperado\`) y devuelve la etiqueta de fábrica. Los avisos que la SD de fábrica siempre tiene (etiqueta en blanco, marca de "no se desmontó bien", contador de libres) no cuentan como daño.

Después corré Actualizar de nuevo. Si una partida rescatada sirve, se pone en `C:\GameStick\biblioteca\partidas\` (con el mismo nombre): como en la SD quedó vacía (0 bytes), Actualizar la devuelve a la SD. Una partida vacía en la SD nunca reemplaza a la copia de la PC.

## Desarrollo

- Tests de la PC: `py -m unittest discover -s pc/tests` y `powershell -File pc\tests\test_gamestick_ps1.ps1`.
- Test de la SD por NBD (Ubuntu, como root): `imagen/test_con_sd.sh`.
- La SD llega a Ubuntu prestada por Windows (NBD), porque WSL no puede usar el lector de tarjetas: ver [docs/gstickos-internals.md](docs/gstickos-internals.md).
- Cómo es la placa y la tarjeta de fábrica: [docs/variante-hcsemi.md](docs/variante-hcsemi.md).
- Diseño: [docs/superpowers/specs/2026-12-16-gamestick-cubegm-design.md](docs/superpowers/specs/2026-12-16-gamestick-cubegm-design.md).
- Plan: [docs/superpowers/plans/2026-12-16-gamestick-cubegm.md](docs/superpowers/plans/2026-12-16-gamestick-cubegm.md).
- Antecedente: el primer intento usó GStickOS, que no arranca en esta placa ([diseño](docs/superpowers/specs/2026-12-16-gamestick-os-design.md), [internos](docs/gstickos-internals.md)).
