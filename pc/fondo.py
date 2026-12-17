"""Cambia el fondo de la lista de juegos de CubeGM y el panel de "Unknown" / estrellas por imágenes propias.

El panel no es información del juego: está dibujado en el fondo de la lista de juegos
(menu.raw dentro de cubegm/ui_<idioma>.cpd), igual que el recuadro de la lista y las leyendas del pie.
- fondo.png: reemplaza el fondo entero (recortado al centro), con un recuadro oscuro para la lista
  y sin leyendas (también se tapan los pedazos que el menú repinta en el pie).
- panel.png: se difumina la zona del panel y se pone la imagen encima, centrada y sin deformar.
- consolas.png: fondo de la pantalla de consolas (cubegm/UI_Res.cpd); se conservan la franja blanca,
  el recuadro celeste y la línea de abajo, que el menú necesita.
- iconos/<consola>.png: ícono de esa consola en la pantalla de consolas (Big/ y Small/ en UI_Res.cpd,
  cuadrados RGB565 sin cabecera); se recorta al centro y lo transparente queda negro.
Además deja el menú solo en Español (México): en cubegm/setting.xml la lista de idiomas queda con ese
único idioma, y en UI_Res.cpd los textos de todos los idiomas se reemplazan por los de Español (México),
por si el menú cargara otro.
Solo usa la biblioteca estándar (corre en Ubuntu).

Formatos:
- .cpd: un zip con las firmas cambiadas (PK\\3\\4 -> WQW\\3, PK\\1\\2 -> WQW\\2, PK\\5\\6 -> WQW\\1)
  y los nombres de archivo con XOR 0xE5.
- menu.raw: índice de rectángulos de 16 bytes (offset u32, 1280, 720, x0, y0, x1, y1 u16);
  el primero es el fondo entero, 1280x720 en RGB565 little-endian.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import struct
import zlib
from pathlib import Path

PANEL = (634, 414, 1208, 518)          # x0, y0, x1, y1 (sin incluir x1, y1) del panel en el fondo
BORDE = 10                             # margen que también se difumina, para que no quede un corte
IDIOMAS = ("ui_es.cpd", "ui_mx.cpd")   # Español y Español Mexicano (el stick viene en Mexicano)
# Dentro de la carpeta de imágenes (<generado>/fondo: gamestick.ps1 pasa a PNG lo que haya en <biblioteca>/fondo)
IMAGEN = "panel.png"
FONDO = "fondo.png"
CONSOLAS = "consolas.png"
ICONOS_CARPETA = "iconos"
# Íconos de la pantalla de consolas, en el orden de la ronda (tabla fija de rkgame)
ICONOS = ("allgames", "favorites", "arcade", "fbn", "mame", "atari2600", "atari5200", "atari7800", "atarilynx",
          "cps1", "cps2", "cps3", "pcengine", "nes", "nesh", "gb", "sfc", "snes", "gbc", "gba", "genesis",
          "gamegear", "megadrive", "ngpc", "psx")
UI_GENERAL = "UI_Res.cpd"              # pantalla de consolas: MenuView.raw (con franja) y MenuBg.raw (limpio)
CARPETA_IDIOMA = "10es_mx"             # textos de Español (México) dentro de UI_Res.cpd
CONFIGURACION = "setting.xml"          # lista de idiomas del menú y el idioma elegido
LISTA = (62, 60, 596, 656)             # recuadro de la lista de juegos
PIE = 650                              # los parches que empiezan más abajo son leyendas del pie

LOCAL, CENTRAL, FINAL = b"WQW\x03", b"WQW\x02", b"WQW\x01"


class FormatoInvalido(Exception):
    pass


# ---------- PNG ----------

def leer_png(datos: bytes) -> tuple[int, int, list[tuple[int, int, int, int]]]:
    """Devuelve (ancho, alto, píxeles RGBA fila por fila). PNG de 8 o 16 bits, sin entrelazar."""
    if datos[:8] != b"\x89PNG\r\n\x1a\n":
        raise FormatoInvalido("no es un PNG (guardala como .png)")
    i, idat, paleta, trns = 8, [], None, None
    ancho = alto = prof = tipo = entrelazado = None
    while i + 8 <= len(datos):
        largo, t = struct.unpack_from(">I4s", datos, i)
        trozo = datos[i + 8:i + 8 + largo]
        if t == b"IHDR":
            ancho, alto, prof, tipo, _, _, entrelazado = struct.unpack(">IIBBBBB", trozo)
        elif t == b"PLTE":
            paleta = [tuple(trozo[k:k + 3]) for k in range(0, len(trozo), 3)]
        elif t == b"tRNS":
            trns = trozo
        elif t == b"IDAT":
            idat.append(trozo)
        elif t == b"IEND":
            break
        i += 12 + largo
    if ancho is None or not idat:
        raise FormatoInvalido("el PNG está incompleto")
    if entrelazado or prof not in (8, 16) or tipo not in (0, 2, 3, 4, 6) or (tipo == 3 and prof != 8):
        raise FormatoInvalido("formato de PNG no soportado (guardala de nuevo como PNG común)")
    canales = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[tipo]
    bpp = canales * prof // 8
    try:
        crudo = zlib.decompress(b"".join(idat))
    except zlib.error:
        raise FormatoInvalido("el PNG está dañado") from None
    paso = ancho * bpp
    if len(crudo) < alto * (paso + 1):
        raise FormatoInvalido("el PNG está incompleto")
    filas, anterior = [], bytearray(paso)
    for y in range(alto):
        filtro, fila = crudo[y * (paso + 1)], bytearray(crudo[y * (paso + 1) + 1:(y + 1) * (paso + 1)])
        for x in range(paso):
            a = fila[x - bpp] if x >= bpp else 0
            b = anterior[x]
            c = anterior[x - bpp] if x >= bpp else 0
            if filtro == 1:
                fila[x] = (fila[x] + a) & 255
            elif filtro == 2:
                fila[x] = (fila[x] + b) & 255
            elif filtro == 3:
                fila[x] = (fila[x] + (a + b) // 2) & 255
            elif filtro == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                fila[x] = (fila[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        filas.append(fila)
        anterior = fila
    paso_canal = prof // 8      # con 16 bits se usa el byte alto de cada canal
    pixeles = []
    for fila in filas:
        valores = fila[::paso_canal]
        for x in range(ancho):
            v = valores[x * canales:(x + 1) * canales]
            if tipo == 6:
                pixeles.append(tuple(v))
            elif tipo == 2:
                pixeles.append((v[0], v[1], v[2], 255))
            elif tipo == 0:
                pixeles.append((v[0], v[0], v[0], 255))
            elif tipo == 4:
                pixeles.append((v[0], v[0], v[0], v[1]))
            else:
                if paleta is None or v[0] >= len(paleta):
                    raise FormatoInvalido("el PNG está dañado")
                alfa = trns[v[0]] if trns and v[0] < len(trns) else 255
                pixeles.append(paleta[v[0]] + (alfa,))
    return ancho, alto, pixeles


def ajustar(ancho: int, alto: int, px: list, caja_w: int, caja_h: int):
    """Escala la imagen para que entre en la caja sin deformarse (promedia al achicar)."""
    escala = min(caja_w / ancho, caja_h / alto)
    nw, nh = max(1, round(ancho * escala)), max(1, round(alto * escala))
    sx, sy = ancho / nw, alto / nh
    salida = []
    for y in range(nh):
        ya, yb = int(y * sy), max(int(y * sy) + 1, min(alto, math.ceil((y + 1) * sy)))
        for x in range(nw):
            xa, xb = int(x * sx), max(int(x * sx) + 1, min(ancho, math.ceil((x + 1) * sx)))
            suma, n = [0, 0, 0, 0], 0
            for yy in range(ya, yb):
                base = yy * ancho
                for xx in range(xa, xb):
                    p = px[base + xx]
                    for k in range(4):
                        suma[k] += p[k]
                    n += 1
            salida.append(tuple(round(s / n) for s in suma))
    return nw, nh, salida


def cubrir(ancho: int, alto: int, px: list, caja_w: int, caja_h: int) -> list:
    """Escala para llenar la caja sin deformar, recortando lo que sobra al centro."""
    escala = max(caja_w / ancho, caja_h / alto)
    ox, oy = (ancho - caja_w / escala) / 2, (alto - caja_h / escala) / 2
    def rango(i, origen, limite):
        a = min(limite - 1, int(origen + i / escala))
        return a, max(a + 1, min(limite, math.ceil(origen + (i + 1) / escala)))
    columnas = [rango(x, ox, ancho) for x in range(caja_w)]
    salida = []
    for y in range(caja_h):
        ya, yb = rango(y, oy, alto)
        for xa, xb in columnas:
            if yb - ya == 1 and xb - xa == 1:
                salida.append(px[ya * ancho + xa])
                continue
            suma, n = [0, 0, 0, 0], 0
            for yy in range(ya, yb):
                for p in px[yy * ancho + xa:yy * ancho + xb]:
                    suma[0] += p[0]; suma[1] += p[1]; suma[2] += p[2]; suma[3] += p[3]  # noqa: E702
                    n += 1
            salida.append(tuple(round(v / n) for v in suma))
    return salida


# ---------- fondo (menu.raw) ----------

def _en_recuadro(x: int, y: int, x0: int, y0: int, x1: int, y1: int, radio: int) -> float:
    """Distancia (en píxeles) desde (x, y) hacia adentro del borde de un rectángulo redondeado; <0 es afuera."""
    cx = min(max(x, x0 + radio), x1 - 1 - radio)
    cy = min(max(y, y0 + radio), y1 - 1 - radio)
    if (cx, cy) != (x, y) and abs(cx - x) > 0 and abs(cy - y) > 0:
        return radio - math.hypot(x - cx, y - cy)
    return min(x - x0, x1 - 1 - x, y - y0, y1 - 1 - y)


def cambiar_fondo(menu: bytes, fondo_png: bytes) -> bytes:
    """Pone la imagen como fondo de la lista, con un recuadro oscuro para la lista y sin leyendas en el pie."""
    off, ancho_total, alto_total = struct.unpack_from("<IHH", menu, 0)
    if (ancho_total, alto_total) != (1280, 720) or len(menu) < off + 1280 * 720 * 2:
        raise FormatoInvalido("el fondo del menú no tiene el formato esperado")
    W, H = 1280, 720
    px = cubrir(*leer_png(fondo_png), W, H)
    x0, y0, x1, y1 = LISTA
    valores = []
    for y in range(H):
        for x in range(W):
            r, g, b, a = px[y * W + x]
            r, g, b = r * a / 255, g * a / 255, b * a / 255            # lo transparente queda negro
            if x0 <= x < x1 and y0 <= y < y1:
                d = _en_recuadro(x, y, x0, y0, x1, y1, 12)
                if d >= 0:
                    if d < 3:                                         # borde claro, como el original
                        r, g, b = (v * 0.2 + 235 * 0.8 for v in (r, g, b))
                    else:                                             # adentro: oscurecido
                        r, g, b = r * 0.45, g * 0.45, b * 0.5 + 10
            valores.append((round(r * 31 / 255) << 11) | (round(g * 63 / 255) << 5) | round(b * 31 / 255))
    nuevo = bytearray(menu)
    struct.pack_into(f"<{W * H}H", nuevo, off, *valores)
    for k in range(1, off // 16):
        p_off, _, _, px0, py0, px1, py1 = struct.unpack_from("<IHHHHHH", menu, 16 * k)
        if py0 >= PIE:
            tapa = [valores[y * W + x] for y in range(py0, py1) for x in range(px0, px1)]
            struct.pack_into(f"<{len(tapa)}H", nuevo, p_off, *tapa)
    return bytes(nuevo)


def _caja(valores: list[float], r: int) -> list[float]:
    n, pre = len(valores), [0.0]
    for v in valores:
        pre.append(pre[-1] + v)
    return [(pre[min(n, i + r + 1)] - pre[max(0, i - r)]) / (min(n, i + r + 1) - max(0, i - r)) for i in range(n)]


def cambiar_panel(menu: bytes, imagen_png: bytes | None) -> bytes:
    """Difumina el panel del fondo y, si hay imagen, la pone centrada encima."""
    off, ancho_total, alto_total = struct.unpack_from("<IHH", menu, 0)
    if (ancho_total, alto_total) != (1280, 720) or len(menu) < off + 1280 * 720 * 2:
        raise FormatoInvalido("el fondo del menú no tiene el formato esperado")
    x0, y0, x1, y1 = PANEL
    X0, Y0, X1, Y1 = x0 - BORDE, y0 - BORDE, x1 + BORDE, y1 + BORDE
    w, h = X1 - X0, Y1 - Y0
    px = lambda i, j: struct.unpack_from("<H", menu, off + 2 * ((Y0 + j) * 1280 + X0 + i))[0]  # noqa: E731
    orig = [[px(i, j) for i in range(w)] for j in range(h)]
    canales = []
    for corrida, mascara in ((11, 31), (5, 63), (0, 31)):
        c = [[(v >> corrida) & mascara for v in fila] for fila in orig]
        for _ in range(3):
            c = [_caja(fila, 18) for fila in c]
            columnas = [_caja([c[j][i] for j in range(h)], 18) for i in range(w)]
            c = [[columnas[i][j] for i in range(w)] for j in range(h)]
        canales.append(c)
    encima = {}
    if imagen_png is not None:
        iw, ih, ipx = ajustar(*leer_png(imagen_png), x1 - x0, y1 - y0)
        ox, oy = x0 + (x1 - x0 - iw) // 2, y0 + (y1 - y0 - ih) // 2
        for j in range(ih):
            for i in range(iw):
                encima[(ox + i - X0, oy + j - Y0)] = ipx[j * iw + i]
    nuevo = bytearray(menu)
    for j in range(h):
        for i in range(w):
            a = min(1.0, min(i, j, w - 1 - i, h - 1 - j) / BORDE)   # se funde con el fondo en el borde
            o = orig[j][i]
            v = [((o >> 11) & 31) * (1 - a) + canales[0][j][i] * a,
                 ((o >> 5) & 63) * (1 - a) + canales[1][j][i] * a,
                 (o & 31) * (1 - a) + canales[2][j][i] * a]
            p = encima.get((i, j))
            if p is not None and p[3]:
                al = p[3] / 255
                v = [v[0] * (1 - al) + p[0] * 31 / 255 * al,
                     v[1] * (1 - al) + p[1] * 63 / 255 * al,
                     v[2] * (1 - al) + p[2] * 31 / 255 * al]
            r, g, b = (max(0, min(m, round(x))) for x, m in zip(v, (31, 63, 31)))
            struct.pack_into("<H", nuevo, off + 2 * ((Y0 + j) * 1280 + X0 + i), (r << 11) | (g << 5) | b)
    return bytes(nuevo)


def _a_rgb(v: int) -> tuple[float, float, float]:
    return ((v >> 11) & 31) * 255 / 31, ((v >> 5) & 63) * 255 / 63, (v & 31) * 255 / 31


def _a_565(r: float, g: float, b: float) -> int:
    r, g, b = (max(0, min(255, x)) for x in (r, g, b))
    return (round(r * 31 / 255) << 11) | (round(g * 63 / 255) << 5) | round(b * 31 / 255)


def cambiar_consolas(limpio: bytes, vista: bytes, imagen_png: bytes) -> tuple[bytes, bytes]:
    """Pone la imagen en los dos fondos de la pantalla de consolas (1280x720 RGB565 sin cabecera).

    La vista es el fondo limpio con blanco encima (más fuerte abajo) y el recuadro celeste. Se calcula
    cuánto blanco tiene cada fila y se cambia solo la parte de abajo que deja ver: lo que el menú
    agregó encima (franja, recuadro, línea) queda igual."""
    W, H = 1280, 720
    if len(limpio) != W * H * 2 or len(vista) != W * H * 2:
        raise FormatoInvalido("el fondo de la pantalla de consolas no tiene el formato esperado")
    b_px = struct.unpack(f"<{W * H}H", limpio)
    v_px = struct.unpack(f"<{W * H}H", vista)
    usr = cubrir(*leer_png(imagen_png), W, H)
    nuevo_limpio, nueva_vista = [], []
    for y in range(H):
        muestras = []
        for x in range(0, W, 4):
            b, v = _a_rgb(b_px[y * W + x]), _a_rgb(v_px[y * W + x])
            muestras += [max(0.0, min(1.0, (v[k] - b[k]) / (255 - b[k]))) for k in range(3) if 255 - b[k] > 40]
        muestras.sort()
        deja_ver = 1 - (muestras[len(muestras) // 2] if muestras else 1.0)
        for x in range(W):
            i = y * W + x
            u = usr[i]
            u = (u[0] * u[3] / 255, u[1] * u[3] / 255, u[2] * u[3] / 255)
            b, v = _a_rgb(b_px[i]), _a_rgb(v_px[i])
            nuevo_limpio.append(_a_565(*u))
            nueva_vista.append(_a_565(*(v[k] + (u[k] - b[k]) * deja_ver for k in range(3))))
    return struct.pack(f"<{W * H}H", *nuevo_limpio), struct.pack(f"<{W * H}H", *nueva_vista)


def aplicar_consolas(cpd: bytes, imagen_png: bytes) -> bytes:
    limpio, vista = cambiar_consolas(leer_de_cpd(cpd, "MenuBg.raw"), leer_de_cpd(cpd, "MenuView.raw"), imagen_png)
    return reemplazar_varios_en_cpd(cpd, {"MenuBg.raw": limpio, "MenuView.raw": vista})


# ---------- íconos de consolas ----------

def cambiar_icono(raw: bytes, imagen_png: bytes) -> bytes:
    """Devuelve el ícono (cuadrado RGB565 del mismo tamaño que <raw>) hecho con la imagen."""
    lado = math.isqrt(len(raw) // 2)
    if lado == 0 or lado * lado * 2 != len(raw):
        raise FormatoInvalido("el ícono de fábrica no tiene el tamaño esperado")
    ancho, alto, px = leer_png(imagen_png)
    salida = [_a_565(*(c * a / 255 for c in (r, g, b))) for r, g, b, a in cubrir(ancho, alto, px, lado, lado)]
    return struct.pack(f"<{lado * lado}H", *salida)


def aplicar_iconos(cpd: bytes, iconos: dict[str, bytes]) -> bytes:
    """Pone en UI_Res.cpd los íconos pedidos ({consola: PNG}), en el tamaño grande y en el chico."""
    cambios = {}
    for consola, imagen in iconos.items():
        for carpeta in ("Big", "Small"):
            nombre = f"{carpeta}/{consola}.raw"
            cambios[nombre] = cambiar_icono(leer_de_cpd(cpd, nombre), imagen)
    return reemplazar_varios_en_cpd(cpd, cambios) if cambios else cpd


def leer_iconos(carpeta: Path) -> tuple[dict[str, bytes], list[str]]:
    """Lee <carpeta>/<consola>.png. Devuelve los que sirven y avisos por los que no."""
    iconos, avisos = {}, []
    if not carpeta.is_dir():
        return iconos, avisos
    for ruta in sorted(carpeta.glob("*.png")):
        consola = ruta.stem.lower()
        if consola not in ICONOS:
            avisos.append(f"El ícono {ICONOS_CARPETA}\\{ruta.stem} no corresponde a ninguna consola: el nombre "
                          f"tiene que ser uno de estos: {', '.join(ICONOS)}.")
            continue
        datos = ruta.read_bytes()
        try:
            leer_png(datos)
        except FormatoInvalido as e:
            avisos.append(f"No se pudo usar el ícono {ICONOS_CARPETA}\\{ruta.stem}: {e}. Queda el de siempre.")
            continue
        iconos[consola] = datos
    return iconos, avisos


# ---------- idioma ----------

_UI = re.compile(rb"\s*<ui\s[^>]*?/>")


def un_solo_idioma(xml: bytes) -> bytes:
    """Deja en setting.xml solo Español (México) en la lista de idiomas, elegido y como idioma por defecto."""
    entradas = list(_UI.finditer(xml))
    mexicano = next((m for m in entradas if b'filename="ui_mx.cpd"' in m.group()), None)
    if mexicano is None:
        raise FormatoInvalido("la lista de idiomas no tiene Español (México)")
    xml = _UI.sub(lambda m: m.group() if m.start() == mexicano.start() else b"", xml)
    xml = re.sub(rb'(<config\b[^>]*?\blanguage=")\d+(")', rb"\g<1>0\2", xml, count=1)
    return re.sub(rb"(<defaultlanguage>)\s*\d+\s*(</defaultlanguage>)", rb"\g<1>0\2", xml, count=1)


def textos_en_todos_los_idiomas(cpd: bytes) -> bytes:
    """En UI_Res.cpd, pone los textos de Español (México) en las carpetas de todos los idiomas."""
    nombres = [n for _, n, _, _ in _locales(cpd)[0]]
    propios = {n.split("/", 1)[1]: n for n in nombres if n.startswith(CARPETA_IDIOMA + "/") and not n.endswith("/")}
    contenidos, cambios = {}, {}
    for n in nombres:
        carpeta, _, archivo = n.partition("/")
        if archivo in propios and carpeta != CARPETA_IDIOMA and re.fullmatch(r"\d\d[a-z_]+", carpeta):
            if archivo not in contenidos:
                contenidos[archivo] = leer_de_cpd(cpd, propios[archivo])
            cambios[n] = contenidos[archivo]
    return reemplazar_varios_en_cpd(cpd, cambios) if cambios else cpd


def sin_palabra_juegos(cpd: bytes) -> bytes:
    """En UI_Res.cpd, deja transparente la palabra JUEGOS (<idioma>/GameNumber.raw, 104x32 ARGB que rkgame
    dibuja con DrawIcon debajo del número de juegos de cada consola) en todos los idiomas."""
    cambios = {}
    for _, nombre, _, _ in _locales(cpd)[0]:
        if nombre.rpartition("/")[2] == "GameNumber.raw":
            transparente = bytes(len(leer_de_cpd(cpd, nombre)))
            if leer_de_cpd(cpd, nombre) != transparente:
                cambios[nombre] = transparente
    return reemplazar_varios_en_cpd(cpd, cambios) if cambios else cpd


# ---------- .cpd ----------

def _nombre(datos, i, largo) -> str:
    return bytes(c ^ 0xE5 for c in datos[i:i + largo]).decode("cp437")


def _locales(datos: bytes):
    """Lista de (posición, nombre, inicio de datos, tamaño comprimido) y dónde empieza el directorio."""
    if datos[:4] != LOCAL:
        raise FormatoInvalido("no es un archivo de interfaz del stick")
    i, salida = 0, []
    while datos[i:i + 4] == LOCAL:
        tc = struct.unpack_from("<I", datos, i + 18)[0]
        nl, el = struct.unpack_from("<HH", datos, i + 26)
        salida.append((i, _nombre(datos, i + 30, nl), i + 30 + nl + el, tc))
        i += 30 + nl + el + tc
    if datos[i:i + 4] != CENTRAL:
        raise FormatoInvalido("el archivo de interfaz está dañado")
    return salida, i


def leer_de_cpd(datos: bytes, nombre: str) -> bytes:
    locales, _ = _locales(datos)
    for i, n, ini, tc in locales:
        if n == nombre:
            metodo = struct.unpack_from("<H", datos, i + 8)[0]
            crudo = datos[ini:ini + tc]
            contenido = zlib.decompress(crudo, -15) if metodo == 8 else crudo
            if zlib.crc32(contenido) != struct.unpack_from("<I", datos, i + 14)[0]:
                raise FormatoInvalido(f"{nombre} está dañado")
            return contenido
    raise FormatoInvalido(f"no tiene {nombre}")


def reemplazar_en_cpd(datos: bytes, nombre: str, contenido: bytes) -> bytes:
    return reemplazar_varios_en_cpd(datos, {nombre: contenido})


def reemplazar_varios_en_cpd(datos: bytes, cambios: dict[str, bytes]) -> bytes:
    locales, inicio_dir = _locales(datos)
    comprimidos = {}
    for contenido in cambios.values():
        if contenido not in comprimidos:
            comprimir = zlib.compressobj(9, zlib.DEFLATED, -15)
            comprimidos[contenido] = (comprimir.compress(contenido) + comprimir.flush(), zlib.crc32(contenido))
    salida, nuevas_pos = bytearray(), {}
    for i, n, ini, tc in locales:
        nuevas_pos[i] = len(salida)
        cab = bytearray(datos[i:ini])
        cuerpo = datos[ini:ini + tc]
        if n in cambios:
            contenido = cambios[n]
            nuevo_comp, crc = comprimidos[contenido]
            struct.pack_into("<H", cab, 6, 0)            # sin bits raros
            struct.pack_into("<H", cab, 8, 8)            # deflate
            struct.pack_into("<III", cab, 14, crc, len(nuevo_comp), len(contenido))
            cuerpo = nuevo_comp
        salida += cab + cuerpo
    inicio_nuevo = len(salida)
    i = inicio_dir
    while datos[i:i + 4] == CENTRAL:
        nl, el, cl = struct.unpack_from("<HHH", datos, i + 28)
        cab = bytearray(datos[i:i + 46 + nl + el + cl])
        n = _nombre(datos, i + 46, nl)
        if n in cambios:
            nuevo_comp, crc = comprimidos[cambios[n]]
            struct.pack_into("<H", cab, 8, 0)
            struct.pack_into("<H", cab, 10, 8)
            struct.pack_into("<III", cab, 16, crc, len(nuevo_comp), len(cambios[n]))
        pos = struct.unpack_from("<I", cab, 42)[0]
        if pos not in nuevas_pos:
            raise FormatoInvalido("el archivo de interfaz está dañado")
        struct.pack_into("<I", cab, 42, nuevas_pos[pos])
        salida += cab
        i += 46 + nl + el + cl
    if datos[i:i + 4] != FINAL:
        raise FormatoInvalido("el archivo de interfaz está dañado")
    fin = bytearray(datos[i:])
    struct.pack_into("<II", fin, 12, len(salida) - inicio_nuevo, inicio_nuevo)
    return bytes(salida + fin)


def aplicar(cpd: bytes, panel_png: bytes | None, fondo_png: bytes | None = None) -> bytes:
    menu = leer_de_cpd(cpd, "menu.raw")
    if fondo_png is not None:
        menu = cambiar_fondo(menu, fondo_png)
    if panel_png is not None or fondo_png is None:
        menu = cambiar_panel(menu, panel_png)
    return reemplazar_en_cpd(cpd, "menu.raw", menu)


# ---------- en la SD ----------

def actualizar_sd(sd: Path, imagenes: Path, respaldo: Path) -> list[str]:
    """Deja los fondos de la SD como piden las imágenes de la carpeta <imagenes> (o los de fábrica si no están).

    fondo.png y panel.png cambian la lista de juegos (ui_es.cpd, ui_mx.cpd); consolas.png, la pantalla
    de consolas (UI_Res.cpd), igual que los íconos de <imagenes>/iconos, y donde además todos los idiomas quedan con los textos de Español (México) y sin la palabra JUEGOS. El original se guarda en <respaldo> la primera vez y siempre se parte de
    esa copia. Devuelve avisos; si alguna imagen no sirve, no toca la SD."""
    sd, carpeta, respaldo = Path(sd), Path(imagenes), Path(respaldo)
    leidas = {}
    for nombre in (IMAGEN, FONDO, CONSOLAS):
        ruta = carpeta / nombre
        leidas[nombre] = ruta.read_bytes() if ruta.is_file() else None
        if leidas[nombre] is not None:
            try:
                leer_png(leidas[nombre])
            except FormatoInvalido as e:
                return [f"No se pudo usar la imagen fondo\\{nombre[:-4]}: {e}. Los fondos del menú quedan como estaban."]
    imagen, fondo_img, consolas_img = leidas[IMAGEN], leidas[FONDO], leidas[CONSOLAS]
    iconos, avisos = leer_iconos(carpeta / ICONOS_CARPETA)
    lista = (lambda o: aplicar(o, imagen, fondo_img)) if imagen is not None or fondo_img is not None else None
    trabajos = [(nombre, lista) for nombre in IDIOMAS]
    trabajos.append((UI_GENERAL, lambda o: sin_palabra_juegos(textos_en_todos_los_idiomas(aplicar_iconos(
        aplicar_consolas(o, consolas_img) if consolas_img is not None else o, iconos)))))
    for nombre, cambiar in trabajos:
        en_sd, copia = sd / "cubegm" / nombre, respaldo / nombre
        if not en_sd.is_file() or (cambiar is None and not copia.is_file()):
            continue
        if not copia.is_file():
            copia.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(en_sd, copia)
        original = copia.read_bytes()
        try:
            deseado = cambiar(original) if cambiar is not None else original
        except FormatoInvalido as e:
            avisos.append(f"No se pudo cambiar el fondo de {nombre}: {e}.")
            continue
        if en_sd.read_bytes() != deseado:
            temporal = en_sd.with_name(nombre + ".nuevo")
            temporal.write_bytes(deseado)
            os.replace(temporal, en_sd)
    return avisos


def fijar_idioma_sd(sd: Path, respaldo: Path) -> list[str]:
    """Deja en cubegm/setting.xml de la SD solo Español (México). Parte del archivo de la SD (el stick
    guarda ahí el volumen y otras opciones); el original queda en <respaldo> la primera vez."""
    en_sd = Path(sd) / "cubegm" / CONFIGURACION
    if not en_sd.is_file():
        return []
    actual = en_sd.read_bytes()
    try:
        deseado = un_solo_idioma(actual)
    except FormatoInvalido:
        return ["La lista de idiomas del menú no tiene Español (México): queda como estaba."]
    copia = Path(respaldo) / CONFIGURACION
    if not copia.is_file():
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(en_sd, copia)
    if deseado != actual:
        temporal = en_sd.with_name(CONFIGURACION + ".nuevo")
        temporal.write_bytes(deseado)
        os.replace(temporal, en_sd)
    return []
