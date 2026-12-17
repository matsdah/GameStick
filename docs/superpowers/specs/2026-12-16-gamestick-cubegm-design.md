# GameStick sobre CubeGM: diseño

Fecha: 2026-12-16. Reemplaza la parte de la SD del diseño `2026-12-16-gamestick-os-design.md`.
GStickOS no arranca en la placa real, que es HCSEMI A3101 (ver `docs/variante-hcsemi.md`).

## Qué quiere el usuario y por qué

El stick tiene que seguir siendo enchufar y jugar. El menú tiene que mostrar **solo los juegos de su
biblioteca**, con sus portadas y nombres, sin los miles de juegos de fábrica.
Lo aprobó el 2026-12-16 ("Sí, seguimos así"), sabiendo que este menú **no tiene contraseña**.

- Metas:
  - Una SD con el sistema de fábrica (CubeGM) intacto y en `roms/` únicamente la biblioteca.
  - Respaldo de las partidas en la PC antes de tocar la SD.
  - Un único doble clic en "Actualizar GameStick.bat".
- No metas:
  - Contraseña o bloqueo, porque CubeGM no los tiene.
  - Cambiar el sistema (`cubegm/`).
  - Ocupar el espacio libre más allá de los 16 GB de la imagen.
- Anti-metas:
  - Formatear o "arreglar" la tarjeta desde Windows: el MBR está mezclado a propósito.
  - Perder una partida guardada.

## Enfoques considerados

1. **Generar en la PC y copiar desde Ubuntu, por la SD prestada por NBD (elegido).** Windows no ve la
   partición, pero Ubuntu sí la monta (`vfat`, offset 32256), y el préstamo NBD ya funciona y tiene pruebas.
2. Arreglar el MBR para que Windows la vea: se descarta. El cargador podría depender del MBR mezclado, y
   además Windows ofrecería formatearla.
3. Usar el "CubeGM Gamelist Builder" de archive.org: herramienta cerrada y desconocida; habría que
   bajarla y correrla. Se descarta.

## Formato que hay que producir (leído de la imagen de fábrica)

- `roms/<carpeta>/gamelist.xml`: UTF-8 con BOM, CRLF, `<?xml version="1.0"?>`, `<gameList>`, tabulado.
  Por juego, en este orden: `gameid`, `path` (`./archivo`), `image` (`./images/<nombre>.png`),
  `video_id`, `class_type`, `game_type`, `timer`, `zh_CN`, `en_US`, `zh_TW`, `ko_KR`, `name`.
  Los nombres por idioma son `"<id de 5 dígitos>  <nombre>"`. `name` es la clave de búsqueda.
- `roms/root.dat`: ZIP (deflate) con `fileinfo.001`, `fileinfo.002` y `fileinfo.003`.
  - Es el índice que lee el menú. Cada archivo es igual a los otros, salvo la cuarta columna:
    nombre en chino simplificado, chino tradicional y coreano.
  - Una línea por juego, LF, en el orden de las consolas de fábrica:
    `<carpeta>/<archivo>\t<id5>  <NOMBRE EN MAYÚSCULAS>\t(lo mismo)\t<id5>  <nombre>\t<clave>\timages/<nombre>.png`.
- Valores por consola (`video_id` = `class_type`, `game_type`, `timer`), según los gamelist de fábrica:

  | Consolas | `video_id` / `class_type` | `game_type` | `timer` |
  |---|---|---|---|
  | nes | 0 | 2 | nes |
  | gb, gbc, gba | 7 | 0 | su carpeta |
  | megadrive | 5 | 0 | megadrive |
  | snes | 6 | 0 | snes |
  | psx | 9 | 0 | psx |
  | arcade | 0 | 0 | /sdcard/game/cps |
  | atari2600 | 15 | 0 | atari2600 |
  | atari7800 | 17 | 0 | atari7800 |
  | gamegear, pcengine, ngpc, atarilynx, atari5200 | -12 | 0 | su carpeta |
- Las partidas están en `cubegm/saves/` y `cubegm/states/`, con el nombre de la ROM: no dependen del `gameid`.

## Diseño

- **Biblioteca:** no cambia (`juegos/<consola>/` y `portadas/<consola>/` en PNG con el mismo nombre).
  `consolas.json` pasa a la lista de CubeGM, con la carpeta de la SD (`ngp` va a `ngpc` y `lynx` a `atarilynx`)
  y los valores de la tabla. Consolas nuevas: atari2600 y atari5200. Las que CubeGM no tiene salen de la lista.
  Una carpeta de la biblioteca de una consola que no existe en CubeGM solo genera aviso si tiene archivos.
- **Generar (PC):** `.generado/cubegm/` con:
  - `roms/<carpeta>/gamelist.xml` para **todas** las carpetas de fábrica; las que no tienen juegos quedan vacías.
  - `roms/<carpeta>/images/*.png`.
  - `roms/root.dat`.
  - `juegos.tsv`, con líneas `origen relativo a la biblioteca \t destino relativo a la SD`.

  Los `gameid` van del 1 en adelante, por consola en el orden de fábrica y por nombre dentro de cada una.
  El nombre es el del archivo. La clave son las letras y números del nombre, en mayúsculas y en minúsculas.
  En PlayStation, un `.cue` va a la SD como su pista de datos con extensión `.img`, como hace la fábrica.
  Probado en el televisor el 2026-12-16: con el `.cue` el menú mostraba "Loading" y volvía.
  Si el `.cue` tiene varias pistas, se usa la primera y se avisa que se pierde la música del CD.
- **Actualizar (Ubuntu, por NBD):**
  1. Monta la FAT32 (`vfat`, `utf8`, offset 32256).
  2. Si no existe `cubegm/rkgame`, la SD no tiene el sistema: código 2.
  3. Respalda `cubegm/saves` y `cubegm/states` en `biblioteca/partidas/`, con historial de lo reemplazado.
  4. En cada carpeta de `roms/` borra lo que no está en `juegos.tsv`, salvo `gamelist.xml` e `images/`.
  5. Copia solo lo que cambió (tamaño o fecha), reemplaza `images/`, los gamelist y `root.dat`, y desmonta.
- **Reinstalar:** respalda las partidas si puede leerlas, graba la imagen de fábrica, actualiza y devuelve
  las partidas a la SD.
- **Revisar:** informa `TAMANO=`, `CUBEGM=SI` o `NO` y `JUEGOS=<n>` (las líneas de `root.dat`). Solo lee.
- **Se quita lo de GStickOS:**
  - lista de RetroArch, configuración y contraseña;
  - partición ext3;
  - armar, instalar e inspeccionar la imagen.

  `ajustes.json` ya no pide contraseña.

## Queda para la prueba en el televisor (decisiones del constructor)

- Si `.cue`+`.bin` abre en el PCSX de CubeGM. Si no, el menú apunta al `.bin` (se cambia en un solo lugar).
- Si el menú respeta las consolas vacías y si muestra portadas de 792×680 (las de fábrica son de 640×480).

## Agregado 2026-12-17: imagen propia en lugar del panel "Unknown"

El panel de estrellas / "Unknown" / "never" / "0" de la lista de juegos está dibujado en el fondo
(`menu.raw` dentro de `cubegm/ui_<idioma>.cpd`); el menú no lee esos datos. A pedido del usuario:
si existe `biblioteca/fondo/panel.png`, Actualizar difumina la zona del panel (x 634–1208, y 414–518)
y pone la imagen centrada y sin deformar; lo que sobra queda difuminado. Se aplica a `ui_es.cpd` y
`ui_mx.cpd` (el stick viene en Español Mexicano). El original se guarda la primera vez en
`<biblioteca>/../respaldo/interfaz/` y siempre se parte de esa copia; sin `panel.png` se vuelve al
original. Una imagen que no se puede leer da un aviso y no toca la SD. Código: `pc/fondo.py`.
Es la única excepción a "no tocar cubegm/".

Ampliación (mismo día): `biblioteca/fondo/fondo.png` reemplaza el fondo entero de la lista
(recortado al centro a 1280×720), con un recuadro oscuro semitransparente en la zona de la lista
(x 62–596, y 60–656) y sin leyendas: los parches de `menu.raw` que empiezan en y ≥ 650 (leyendas
del pie que el menú repinta) se tapan con el fondo nuevo. Las barras de la fila elegida no se tocan.
Si además hay `panel.png`, se aplica encima; si no, la zona del panel muestra el fondo limpio.

Ampliación 2: `biblioteca/fondo/consolas.png` cambia `cubegm/UI_Res.cpd`: `MenuBg.raw` (fondo limpio,
1280×720 RGB565 sin cabecera) pasa a ser la imagen, y en `MenuView.raw` (pantalla de consolas = MenuBg
+ blanco degradado + recuadro celeste + línea) se estima por fila cuánto blanco hay comparándolo con
MenuBg y se reemplaza solo lo que se ve del fondo: vista + (imagen − limpio) × (1 − blanco). Así la
franja, el recuadro y la línea quedan iguales. Respaldo y vuelta atrás como con los otros fondos.

Ampliación 3 (íconos): `biblioteca/iconos/<consola>.*` → Windows lo pasa a `.generado/cubegm/fondo/iconos/<consola>.png`
(nombre en minúsculas, lado mayor hasta 1000 px; si hay varios formatos gana PNG) → `fondo.aplicar_iconos`
reemplaza `Big/<consola>.raw` y `Small/<consola>.raw` de UI_Res.cpd (cuadrados RGB565 LE sin cabecera; el
lado sale del tamaño del original: 227 y 205 en fábrica), recortando al centro (`cubrir`) y con alfa sobre
negro. Los 25 nombres salen de la tabla de íconos de rkgame (0x5225e4), en el orden de la ronda:
allgames, favorites, arcade, fbn, mame, atari2600, atari5200, atari7800, atarilynx, cps1, cps2, cps3, pcengine, nes, nesh, gb, sfc, snes, gbc, gba, genesis, gamegear, megadrive, ngpc, psx. Nombre desconocido o imagen rota: aviso y se omite solo ese ícono. Siempre se parte del respaldo, así
que borrar la imagen devuelve el de fábrica. Probado sobre el UI_Res.cpd de fábrica: solo cambian esos dos archivos. Confirmado en la tele (2026-12-17) con 14 íconos propios (JPEG de 512 y 1000 px).

## Agregado 2026-12-17: sonido de los botones (`sonido.py`)

setting.xml: `<sound><bgm file="" /><effect0 file="Button1.wav" /><effect1 file="Button1.wav" /></sound>`.
rkgame (función en 0x41f0c0, cerca de `jpeg_dec` en la tabla de símbolos) busca `effect0`/`effect1` con mxml,
abre `<work_path>/<file>`, lee 44 bytes fijos y toma canales (+22), Hz (+24), bits (+34) y largo de datos (+40)
sin recorrer bloques: un WAV con LIST u otros bloques antes de `data` se leería mal. Por eso todo WAV se
reescribe con cabecera mínima (PCM 16 bits mono 22050 Hz; los de fábrica son 8 bits 11025/22050 y 16 bits
48000, así que el menú acepta varios formatos). main_Menu toca effect0 y effect1 con teclas distintas (64 y
128 de mui_ReadJoystick); no está confirmado cuál es cuál en el control. `boton1` → effect0 y effect1,
`boton2` → effect1, `sin sonido.*` → `gs_silencio.wav` (50 ms en silencio: un nombre vacío haría abrir la
carpeta cubegm). Probado con setting.xml y chord.wav de fábrica: solo cambian los dos atributos `file`.
Sin probar en la tele todavía.

## Agregado 2026-12-17: sin "N JUEGOS" debajo de cada consola

Pedido del usuario: sacar la numeración de la pantalla de consolas (la lista de juegos no tiene números: no hay
formato ni dibujo para eso). En main_ui: `sprintf(StrTemp, "%d", GameNumber[i])` y `mui_outputxy_t` (texto,
x ≈ 282 − ancho/2, y 669) en 0x413cf4, 0x41405c y 0x415ee8; después `DrawIcon` de `<idioma>/GameNumber.raw`
(104×32, 32 bits con alfa en los 5 bits altos: la palabra JUEGOS, distinta en cada idioma). El "%d" es el mismo
texto que usan otras pantallas (0x41b868…), así que no se toca: las tres `bal` se cambian por `nop` (el
segmento de código va del byte 0 a 0x400000, así que el lugar en el archivo es dirección − 0x400000; el
retardo y lo que sigue no usan el resultado). La palabra se deja transparente (ceros) en UI_Res.cpd.
Primera modificación del programa en sí (aprobada por el usuario sabiendo el riesgo de que el stick lo
revise): `programa.py` solo lo cambia si los 3 lugares tienen el código de fábrica o ya `nop`, guarda el
original en respaldo/interfaz/rkgame. Probado sobre la copia de fábrica: cambian solo esos 12 bytes.
Sin probar en la tele.

## Agregado 2026-12-17: música del menú

rkgame (0x41fc14): si `<bgm file>` no está vacío abre `<work_path>/<file>`, lo carga entero (fseek/ftell/
malloc/fread) y fija la estructura del sonido: +4 = 1, +8 = 1, +12 = 1 (canales − 1), +16 = 22050, +20 = 1.
**Corrección:** primero lo leí como PCM crudo, pero SoundPlay (0x4201c8) con +4 == 1 crea un decodificador
MP3 (MP3InitDecoder, Helix `xmp3_*`) y Mp3DecodeLoop (0x420c8c) decodifica cuadro a cuadro; al terminar, si
+20 != 0 vuelve al principio (bucle). La salida se toca a 22050 Hz estéreo, así que el archivo tiene que ser
MPEG-2 capa 3, 22050 Hz, estéreo, como el `Back_In_The_City.mp3` de fábrica (fff2 90 40, sin usar porque
bgm viene vacío). Con PCM crudo MP3FindSyncWord no encuentra cuadro (SoundPlay reintenta para siempre en
0x420384: el menú se colgaría) o decodifica basura. gamestick.ps1 `Convert-MusicaMenu` usa WinRT
`MediaTranscoder` con `MediaEncodingProfile.CreateMp3` (22050 Hz, 2 canales, 80 kbps; sale MPEG-2 capa 3
con etiqueta ID3) y `sonido.actualizar_musica_sd` lo revisa (`preparar_mp3`), le saca las ID3 y escribe
`cubegm/gs_musica.mp3`; borra el `gs_musica.pcm` de la versión anterior. Sin límite de duración: 4:39 ≈ 2,8 MB.
Probado con una canción del usuario (64 s, 639 KB). Sin probar en la tele.

## Agregado 2026-12-17: cantidad de juegos por consola (`cubegm/fileinfo`)

`cubegm/fileinfo` es texto sin fin de línea: `total,favoritos,` y la cantidad de juegos de cada
carpeta en el orden del menú (arcade, fbneo, mame, atari2600, atari5200, atari7800, atarilynx, cps1,
cps2, cps3, pcengine, nes, nesh, gb, sfc, snes, gbc, gba, genesis, gamegear, megadrive, ngpc, psx);
los números de fábrica coinciden con su root.dat. Actualizar lo reescribe contando las líneas de
`fileinfo.001` del root.dat generado, conserva el número de favoritos y guarda el original en
`respaldo/interfaz/fileinfo`. Objetivo: que el menú oculte las consolas sin juegos. Resultado en la tele:
no las oculta (las cantidades quedan igual, no molestan). Ocultarlas borrando sus carpetas de `roms/` quedó
para más adelante, a pedido del usuario.
Leído en rkgame (desensamblado propio, MIPS32 LE): `main_Menu` lee `cubegm/fileinfo` en `GameNumber[25]`
(strtol de 25 valores separados por coma) y `main_ui` solo lo usa para escribir el número debajo del ícono
(y=669). La pantalla de consolas es una ronda fija de 25 lugares (tabla de íconos en 0x5225e4: allgames,
favorites y las 23 consolas): izquierda es `(i+24)%25` y derecha `(i+1)%25`, sin mirar cantidades ni carpetas.
Ocultar consolas vacías solo se podría cambiando rkgame; descartado.

## Agregado 2026-12-17: un solo idioma (Español México)

- `cubegm/setting.xml` (lo escribe el stick: volumen, idioma elegido, etc.) tiene la lista de idiomas
  como `<ui name="09 ESPANOL MEXICANO" filename="ui_mx.cpd" gamelist="0" />`, el elegido en
  `<config language="N">` y el de fábrica en `<defaultlanguage>`. Actualizar deja solo la entrada de
  `ui_mx.cpd` y pone los dos índices en 0, partiendo del archivo de la SD (conserva lo que cambió el
  stick). Sin esa entrada no toca nada y avisa.
- rkgame elige la carpeta de textos de `UI_Res.cpd` (`01ar` … `31tw`) con una tabla interna por índice que
  no pudimos leer; por eso todos los archivos de esas carpetas se reemplazan por los de `10es_mx`
  (651 archivos, misma lista de nombres). Así, sea cual sea el índice, los textos salen en Español (México).
- El botón Idioma de la configuración queda (está dentro de rkgame). Originales en `respaldo/interfaz/`.

## Agregado 2026-12-17: SD con la FAT dañada y "Reparar"

Caso real: el stick se apagó mientras agrandaba `cubegm/saves/Pokemon - Light Platinum.sav`; la entrada
de carpeta decía más bytes que la cadena de clusters ("invalid cluster chain"). Leerla da EIO y el kernel
pone la FAT en solo lectura.
- Actualizar respalda primero las partidas con la SD montada en solo lectura. Una partida ilegible no frena
  a las demás ni deja un pedazo en la PC (se escribe en `.parcial` y se reemplaza al final); si hubo alguna,
  sale con 9 sin escribir nada en la SD.
- Modo Reparar (`con_sd.sh reparar`, `pc/reparar.py`): copia arranque, reservados y FATs a
  `respaldo/reparar-sd/<fecha>/tablas-fat.img`; respalda partidas; rescata las ilegibles leyendo
  `st_size` bytes crudos desde su primer bloque (FIBMAP), porque el stick las escribe seguidas;
  `fsck.fat -n` y, si hay daños, `fsck.fat -a -w -f`; vuelve a poner la etiqueta de fábrica (11 espacios,
  que fsck cambia); verifica con `fsck.fat -n`. fsck sale con 1 también en la imagen de fábrica (etiqueta
  en blanco, bit sucio, contador de libres): `reparar.py problemas` filtra esos avisos.
- Resultado real: fsck dejó la partida en 0 bytes (su primer cluster figuraba libre) y guardó la cadena suelta
  en `FSCK0000.REC`; el rescate crudo y el .REC eran idénticos y la partida estaba entera (28 secciones de
  Pokémon con firma 0x08012025 y checksum correctos). Regla nueva: una partida de 0 bytes en la SD no pisa
  la copia de la PC, y Actualizar le devuelve la de la PC (`devolver_vacias`).
