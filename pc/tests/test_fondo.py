import io
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fondo  # noqa: E402

W, H = 1280, 720


def png(ancho, alto, pixeles, tipo=6):
    """PNG de prueba sin filtros. pixeles: lista de tuplas (r,g,b[,a]) fila por fila."""
    canales = {2: 3, 6: 4}[tipo]
    filas = b"".join(b"\0" + bytes(c for p in pixeles[y * ancho:(y + 1) * ancho] for c in p[:canales])
                     for y in range(alto))

    def trozo(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, tipo, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))


def menu_raw(color=0x1234):
    """Como el menu.raw de fábrica: índice de rectángulos (16 bytes c/u) + fondo 1280x720 RGB565 + un parche."""
    indice = 3 * 16
    fondo_px = [color] * (W * H)
    for y in range(fondo.PANEL[1], fondo.PANEL[3]):
        for x in range(fondo.PANEL[0], fondo.PANEL[2]):
            fondo_px[y * W + x] = 0xFFFF if x % 2 else 0x0000   # rayado, como las letras del panel
    datos_fondo = struct.pack(f"<{W * H}H", *fondo_px)
    parche = b"\xAB\xCD" * (448 * 44)            # barra de la fila elegida
    pie = b"\x11\x22" * (128 * 18)               # leyenda del pie ("MENÚ PRINCIPAL" en Favoritos)
    cab = (struct.pack("<IHHHHHH", indice, W, H, 0, 0, W, H)
           + struct.pack("<IHHHHHH", indice + len(datos_fondo), W, H, 102, 94, 550, 138)
           + struct.pack("<IHHHHHH", indice + len(datos_fondo) + len(parche), W, H, 88, 674, 216, 692))
    return cab + datos_fondo + parche + pie


def a_cpd(datos_zip: bytes) -> bytes:
    """Convierte un zip normal al formato .cpd del stick (firmas WQW y nombres con XOR 0xE5)."""
    d = bytearray(datos_zip)
    i = 0
    while d[i:i + 4] == b"PK\x03\x04":
        tc, nl, el = struct.unpack_from("<I", d, i + 18)[0], *struct.unpack_from("<HH", d, i + 26)
        d[i:i + 4] = b"WQW\x03"
        d[i + 30:i + 30 + nl] = bytes(c ^ 0xE5 for c in d[i + 30:i + 30 + nl])
        i += 30 + nl + el + tc
    while d[i:i + 4] == b"PK\x01\x02":
        nl, el, cl = struct.unpack_from("<HHH", d, i + 28)
        d[i:i + 4] = b"WQW\x02"
        d[i + 46:i + 46 + nl] = bytes(c ^ 0xE5 for c in d[i + 46:i + 46 + nl])
        i += 46 + nl + el + cl
    assert d[i:i + 4] == b"PK\x05\x06"
    d[i:i + 4] = b"WQW\x01"
    return bytes(d)


def de_cpd(datos: bytes) -> zipfile.ZipFile:
    """Lo inverso, para leer con zipfile lo que arma fondo.py (revisión independiente)."""
    d = bytearray(datos)
    i = 0
    while d[i:i + 4] == b"WQW\x03":
        tc, nl, el = struct.unpack_from("<I", d, i + 18)[0], *struct.unpack_from("<HH", d, i + 26)
        d[i:i + 4] = b"PK\x03\x04"
        d[i + 30:i + 30 + nl] = bytes(c ^ 0xE5 for c in d[i + 30:i + 30 + nl])
        i += 30 + nl + el + tc
    while d[i:i + 4] == b"WQW\x02":
        nl, el, cl = struct.unpack_from("<HHH", d, i + 28)
        d[i:i + 4] = b"PK\x01\x02"
        d[i + 46:i + 46 + nl] = bytes(c ^ 0xE5 for c in d[i + 46:i + 46 + nl])
        i += 46 + nl + el + cl
    assert d[i:i + 4] == b"WQW\x01", "falta el final del archivo"
    d[i:i + 4] = b"PK\x05\x06"
    return zipfile.ZipFile(io.BytesIO(bytes(d)))


def cpd_de_fabrica(menu: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("button1.raw", b"boton" * 100)
        z.writestr("menu.raw", menu)
        z.writestr("ui.cfg", "[Config]\r\nstarcode=☆\r\n".encode("utf-8"))
    return a_cpd(buf.getvalue())


def pixel(raw: bytes, x: int, y: int) -> int:
    off = struct.unpack_from("<I", raw, 0)[0]
    return struct.unpack_from("<H", raw, off + 2 * (y * W + x))[0]


def rgb565(r, g, b):
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


class TestPNG(unittest.TestCase):
    def test_lee_rgba_y_rgb(self):
        p = [(255, 0, 0, 255), (0, 255, 0, 128), (0, 0, 255, 0), (10, 20, 30, 255)]
        self.assertEqual(fondo.leer_png(png(2, 2, p)), (2, 2, p))
        self.assertEqual(fondo.leer_png(png(2, 2, p, tipo=2)), (2, 2, [c[:3] + (255,) for c in p]))

    def test_lee_filas_con_filtros(self):
        # Filtro Sub (1) y Paeth (4), los que usan casi todos los programas.
        def trozo(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        filas = bytes([1, 10, 20, 30, 5, 5, 5]) + bytes([4, 1, 1, 1, 2, 2, 2])
        datos = (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
                 + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))
        self.assertEqual(fondo.leer_png(datos)[2],
                         [(10, 20, 30, 255), (15, 25, 35, 255), (11, 21, 31, 255), (17, 27, 37, 255)])

    def test_no_png_da_error_claro(self):
        with self.assertRaises(fondo.FormatoInvalido):
            fondo.leer_png(b"\xff\xd8\xff\xe0 esto es un JPG")


class TestAjustar(unittest.TestCase):
    def test_entra_en_la_caja_sin_deformarse(self):
        w, h, px = fondo.ajustar(1000, 100, [(200, 0, 0, 255)] * 100000, 574, 104)
        self.assertEqual((w, h), (574, 57))
        self.assertEqual(len(px), w * h)
        self.assertEqual(px[0], (200, 0, 0, 255))
        w, h, _ = fondo.ajustar(100, 100, [(0, 0, 0, 255)] * 10000, 574, 104)
        self.assertEqual((w, h), (104, 104))

    def test_achicar_promedia(self):
        px = [(0, 0, 0, 255), (200, 200, 200, 255)] * 2
        self.assertEqual(fondo.ajustar(2, 2, px, 1, 1), (1, 1, [(100, 100, 100, 255)]))


class TestCPD(unittest.TestCase):
    def test_reemplaza_un_archivo_y_deja_el_resto_igual(self):
        original = cpd_de_fabrica(b"viejo" * 1000)
        nuevo = fondo.reemplazar_en_cpd(original, "menu.raw", b"nuevo" * 1000)
        with de_cpd(nuevo) as z:
            self.assertEqual(z.namelist(), ["button1.raw", "menu.raw", "ui.cfg"])
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("menu.raw"), b"nuevo" * 1000)
            self.assertEqual(z.read("button1.raw"), b"boton" * 100)
            self.assertEqual(z.read("ui.cfg"), "[Config]\r\nstarcode=☆\r\n".encode("utf-8"))
        self.assertEqual(fondo.leer_de_cpd(nuevo, "menu.raw"), b"nuevo" * 1000)

    def test_archivo_que_no_es_cpd(self):
        with self.assertRaises(fondo.FormatoInvalido):
            fondo.leer_de_cpd(b"PK\x03\x04 un zip comun", "menu.raw")


class TestPanel(unittest.TestCase):
    def test_sin_imagen_el_panel_se_difumina(self):
        raw = fondo.cambiar_panel(menu_raw(), None)
        self.assertEqual(len(raw), len(menu_raw()))
        # El rayado blanco y negro se vuelve un gris parejo.
        centro, vecino = pixel(raw, 921, 466) >> 11, pixel(raw, 922, 466) >> 11
        self.assertTrue(8 <= centro <= 23, centro)
        self.assertLessEqual(abs(centro - vecino), 1)
        self.assertEqual(pixel(raw, 100, 100), 0x1234)       # lejos del panel no cambia
        self.assertEqual(raw[-len(b"\x11\x22" * (128 * 18)):], b"\x11\x22" * (128 * 18))  # los parches quedan igual

    def test_con_imagen_queda_centrada_en_el_panel(self):
        img = png(2, 1, [(255, 0, 0, 255), (0, 0, 255, 255)])  # se agranda a 208x104
        raw = fondo.cambiar_panel(menu_raw(), img)
        x0, y0, x1, y1 = fondo.PANEL
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        self.assertEqual(pixel(raw, cx - 50, cy), rgb565(255, 0, 0))
        self.assertEqual(pixel(raw, cx + 50, cy), rgb565(0, 0, 255))
        self.assertNotIn(pixel(raw, x0 + 5, cy), (rgb565(255, 0, 0), rgb565(0, 0, 255)))  # costado: difuminado

    def test_transparencia_deja_ver_el_difuminado(self):
        img = png(1, 1, [(255, 0, 0, 0)])
        self.assertEqual(fondo.cambiar_panel(menu_raw(), img), fondo.cambiar_panel(menu_raw(), None))

    def test_aplicar_sobre_cpd(self):
        original = cpd_de_fabrica(menu_raw())
        nuevo = fondo.aplicar(original, png(1, 1, [(0, 255, 0, 255)]))
        raw = fondo.leer_de_cpd(nuevo, "menu.raw")
        x0, y0, x1, y1 = fondo.PANEL
        self.assertEqual(pixel(raw, (x0 + x1) // 2, (y0 + y1) // 2), rgb565(0, 255, 0))


VERDE, ROJO, AZUL = (0, 255, 0, 255), (255, 0, 0, 255), (0, 0, 255, 255)


def parche(raw: bytes, k: int) -> list[int]:
    off, _, _, x0, y0, x1, y1 = struct.unpack_from("<IHHHHHH", raw, 16 * k)
    return list(struct.unpack_from(f"<{(x1 - x0) * (y1 - y0)}H", raw, off))


class TestFondoCompleto(unittest.TestCase):
    def test_reemplaza_el_fondo(self):
        raw = fondo.cambiar_fondo(menu_raw(), png(16, 9, [VERDE] * 144))
        self.assertEqual(len(raw), len(menu_raw()))
        self.assertEqual(pixel(raw, 1000, 100), rgb565(0, 255, 0))
        self.assertEqual(pixel(raw, 921, 466), rgb565(0, 255, 0))   # donde estaba el panel: limpio

    def test_recorta_al_centro_sin_deformar(self):
        img = png(32, 9, [ROJO if x < 16 else AZUL for _ in range(9) for x in range(32)])
        raw = fondo.cambiar_fondo(menu_raw(), img)
        self.assertEqual(pixel(raw, 300, 30), rgb565(255, 0, 0))
        self.assertEqual(pixel(raw, 1000, 30), rgb565(0, 0, 255))

    def test_recuadro_oscuro_para_la_lista(self):
        raw = fondo.cambiar_fondo(menu_raw(), png(16, 9, [VERDE] * 144))
        x0, y0, x1, y1 = fondo.LISTA
        adentro = (pixel(raw, (x0 + x1) // 2, (y0 + y1) // 2) >> 5) & 63
        self.assertLess(adentro, 40)                      # más oscuro que el verde de afuera (63)
        self.assertGreater(adentro, 10)                   # pero se sigue viendo la imagen
        borde = pixel(raw, x0 + 1, (y0 + y1) // 2)
        self.assertGreater(borde >> 11, 20)               # borde claro (el verde puro no tiene rojo)

    def test_borra_las_leyendas_del_pie(self):
        raw = fondo.cambiar_fondo(menu_raw(), png(16, 9, [VERDE] * 144))
        self.assertEqual(set(parche(raw, 2)), {rgb565(0, 255, 0)})
        self.assertEqual(set(parche(raw, 1)), {0xCDAB})   # la barra de la fila elegida queda igual

    def test_fondo_y_panel_juntos(self):
        original = cpd_de_fabrica(menu_raw())
        nuevo = fondo.aplicar(original, png(1, 1, [ROJO]), png(16, 9, [VERDE] * 144))
        raw = fondo.leer_de_cpd(nuevo, "menu.raw")
        x0, y0, x1, y1 = fondo.PANEL
        self.assertEqual(pixel(raw, (x0 + x1) // 2, (y0 + y1) // 2), rgb565(255, 0, 0))
        self.assertEqual(pixel(raw, 1000, 100), rgb565(0, 255, 0))


GRIS, CIAN = 0x8410, 0x07FF


def ui_res_de_fabrica() -> bytes:
    """Como cubegm/UI_Res.cpd: MenuBg (fondo limpio) y MenuView (mismo fondo + franja blanca + recuadro)."""
    limpio = [GRIS] * (W * H)
    vista = list(limpio)
    for y in range(500, H):                       # 500-599: blanco a medias; 600 en adelante: blanco
        for x in range(W):
            vista[y * W + x] = 0xFFFF if y >= 600 else 0xC618
    for x in range(200, 210):
        vista[610 * W + x] = CIAN                 # recuadro celeste de la consola elegida
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Big/psx.raw", b"icono" * 50)
        z.writestr("MenuBg.raw", struct.pack(f"<{W * H}H", *limpio))
        z.writestr("MenuView.raw", struct.pack(f"<{W * H}H", *vista))
    return a_cpd(buf.getvalue())


def px_crudo(raw: bytes, x: int, y: int) -> int:
    return struct.unpack_from("<H", raw, 2 * (y * W + x))[0]


class TestConsolas(unittest.TestCase):
    def setUp(self):
        self.nuevo = fondo.aplicar_consolas(ui_res_de_fabrica(), png(16, 9, [VERDE] * 144))

    def test_fondo_limpio_es_la_imagen(self):
        limpio = fondo.leer_de_cpd(self.nuevo, "MenuBg.raw")
        self.assertEqual({px_crudo(limpio, x, y) for x, y in ((0, 0), (640, 360), (1279, 719))}, {rgb565(0, 255, 0)})

    def test_vista_conserva_franja_y_recuadro(self):
        vista = fondo.leer_de_cpd(self.nuevo, "MenuView.raw")
        self.assertEqual(px_crudo(vista, 100, 100), rgb565(0, 255, 0))   # arriba: tu imagen
        self.assertEqual(px_crudo(vista, 100, 650), 0xFFFF)              # franja blanca
        self.assertEqual(px_crudo(vista, 205, 610), CIAN)                # recuadro
        medio = px_crudo(vista, 100, 550)                                # blanco a medias sobre tu imagen
        self.assertTrue(40 <= (medio >> 5) & 63 <= 63 and 10 <= medio >> 11 <= 24, hex(medio))

    def test_lo_demas_queda_igual(self):
        self.assertEqual(fondo.leer_de_cpd(self.nuevo, "Big/psx.raw"), b"icono" * 50)


GRANDE, CHICO = 227, 205                     # lados de los íconos de fábrica (Big/ y Small/)


def ui_res_con_iconos() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for consola in ("psx", "gba"):
            z.writestr(f"Big/{consola}.raw", struct.pack("<H", GRIS) * GRANDE * GRANDE)
            z.writestr(f"Small/{consola}.raw", struct.pack("<H", GRIS) * CHICO * CHICO)
        z.writestr("MenuBg.raw", b"fondo")
    return a_cpd(buf.getvalue())


def todo_de_un_color(raw: bytes) -> set[int]:
    return set(struct.unpack(f"<{len(raw) // 2}H", raw))


class TestIconos(unittest.TestCase):
    def test_lista_de_consolas_en_el_orden_de_la_ronda(self):
        self.assertEqual(fondo.ICONOS, (
            "allgames", "favorites", "arcade", "fbn", "mame", "atari2600", "atari5200", "atari7800", "atarilynx",
            "cps1", "cps2", "cps3", "pcengine", "nes", "nesh", "gb", "sfc", "snes", "gbc", "gba", "genesis",
            "gamegear", "megadrive", "ngpc", "psx"))

    def test_llena_los_dos_tamanos_y_no_toca_los_demas(self):
        nuevo = fondo.aplicar_iconos(ui_res_con_iconos(), {"psx": png(4, 4, [ROJO] * 16)})
        with de_cpd(nuevo) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.read("Big/psx.raw")), GRANDE * GRANDE * 2)
            self.assertEqual(todo_de_un_color(z.read("Big/psx.raw")), {rgb565(255, 0, 0)})
            self.assertEqual(len(z.read("Small/psx.raw")), CHICO * CHICO * 2)
            self.assertEqual(todo_de_un_color(z.read("Small/psx.raw")), {rgb565(255, 0, 0)})
            self.assertEqual(todo_de_un_color(z.read("Big/gba.raw")), {GRIS})
            self.assertEqual(z.read("MenuBg.raw"), b"fondo")

    def test_imagen_no_cuadrada_se_recorta_al_centro(self):
        raw = fondo.cambiar_icono(struct.pack("<H", GRIS) * GRANDE * GRANDE, png(3, 1, [ROJO, VERDE, AZUL]))
        self.assertEqual(todo_de_un_color(raw), {rgb565(0, 255, 0)})

    def test_lo_transparente_queda_negro(self):
        raw = fondo.cambiar_icono(struct.pack("<H", GRIS) * CHICO * CHICO, png(1, 1, [(255, 0, 0, 0)]))
        self.assertEqual(todo_de_un_color(raw), {0})

    def test_icono_que_no_es_cuadrado_no_se_toca(self):
        with self.assertRaises(fondo.FormatoInvalido):
            fondo.cambiar_icono(b"icono" * 50, png(1, 1, [ROJO]))


SETTING_FABRICA = ('<?xml version="1.0" encoding="utf-8" ?> <autorun file="" driver="" /> '
                   '<defaultlanguage>6</defaultlanguage>\n<displayfps>0</displayfps> <autorestore>01</autorestore> '
                   '<config\nlanguage="9" volume="8" /> <ui name="00 ARABIC" filename="ui_ar.cpd"\ngamelist="0" /> '
                   '<ui name="08 ESPANOL" filename="ui_es.cpd" gamelist="0" /> <ui\n'
                   'name="09 ESPANOL MEXICANO" filename="ui_mx.cpd" gamelist="0" /> <ui name="סיברית 13"\n'
                   'filename="ui_he.cpd" gamelist="0" /> <ui name="29 简体中文"\nfilename="ui_cn.cpd" gamelist="1" /> '
                   '<sound> <bgm file="" /> <effect0\nfile="Button1.wav" /> <effect1 file="Button1.wav" /> </sound>\n'
                   ).encode("utf-8")
MEXICANO = b'<ui\nname="09 ESPANOL MEXICANO" filename="ui_mx.cpd" gamelist="0" />'


class TestUnSoloIdioma(unittest.TestCase):
    def test_deja_solo_espanol_mexicano_y_lo_elige(self):
        xml = fondo.un_solo_idioma(SETTING_FABRICA)
        self.assertEqual(xml.count(b"<ui"), 1)
        self.assertIn(MEXICANO, xml)
        self.assertIn(b'language="0" volume="8"', xml)                  # el único de la lista
        self.assertIn(b"<defaultlanguage>0</defaultlanguage>", xml)     # y el que vuelve al restablecer
        self.assertIn(b'<effect1 file="Button1.wav" /> </sound>', xml)  # lo demás queda igual
        self.assertIn(b"<autorestore>01</autorestore>", xml)

    def test_dos_veces_da_lo_mismo(self):
        una = fondo.un_solo_idioma(SETTING_FABRICA)
        self.assertEqual(fondo.un_solo_idioma(una), una)

    def test_sin_espanol_mexicano_da_error(self):
        with self.assertRaises(fondo.FormatoInvalido):
            fondo.un_solo_idioma(b'<config language="0" /> <ui name="06 ENGLISH US" filename="ui_en.cpd" />')


def ui_res_con_idiomas() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for carpeta, texto in (("01ar", b"arabe"), ("07en", b"ingles"), ("10es_mx", b"mexicano")):
            z.writestr(carpeta + "/", b"")
            z.writestr(f"{carpeta}/Title_Menu.raw", texto * 100)
            z.writestr(f"{carpeta}/FootMain.raw", texto * 50)
        z.writestr("07en/SoloIngles.raw", b"solo")
        z.writestr("Big/psx.raw", b"icono" * 50)
        z.writestr("MenuBg.raw", b"fondo")
    return a_cpd(buf.getvalue())


class TestTextosDeIdioma(unittest.TestCase):
    def test_todos_los_idiomas_quedan_en_espanol_mexicano(self):
        original = ui_res_con_idiomas()
        with de_cpd(fondo.textos_en_todos_los_idiomas(original)) as z, de_cpd(original) as o:
            self.assertEqual(z.namelist(), o.namelist())
            self.assertIsNone(z.testzip())
            for carpeta in ("01ar", "07en", "10es_mx"):
                self.assertEqual(z.read(f"{carpeta}/Title_Menu.raw"), b"mexicano" * 100)
                self.assertEqual(z.read(f"{carpeta}/FootMain.raw"), b"mexicano" * 50)
            self.assertEqual(z.read("07en/SoloIngles.raw"), b"solo")   # sin equivalente: queda
            self.assertEqual(z.read("Big/psx.raw"), b"icono" * 50)
            self.assertEqual(z.read("MenuBg.raw"), b"fondo")

    def test_sin_carpeta_mexicana_no_cambia_nada(self):
        original = ui_res_de_fabrica()
        self.assertEqual(fondo.textos_en_todos_los_idiomas(original), original)

    def test_varios_cambios_de_una_vez(self):
        nuevo = fondo.reemplazar_varios_en_cpd(cpd_de_fabrica(b"viejo"), {"menu.raw": b"m", "ui.cfg": b"c"})
        with de_cpd(nuevo) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual((z.read("menu.raw"), z.read("ui.cfg"), z.read("button1.raw")), (b"m", b"c", b"boton" * 100))


def ui_res_con_palabra_juegos() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for carpeta in ("09es", "10es_mx", "07en"):
            z.writestr(f"{carpeta}/GameNumber.raw", b"\xff\x10\x20\xff" * 104 * 32)
            z.writestr(f"{carpeta}/Back0.raw", b"boton")
        z.writestr("MenuBg.raw", b"fondo")
    return a_cpd(buf.getvalue())


class TestPalabraJuegos(unittest.TestCase):
    def test_queda_transparente_en_todos_los_idiomas(self):
        nuevo = fondo.sin_palabra_juegos(ui_res_con_palabra_juegos())
        for carpeta in ("09es", "10es_mx", "07en"):
            self.assertEqual(fondo.leer_de_cpd(nuevo, f"{carpeta}/GameNumber.raw"), bytes(4 * 104 * 32))
            self.assertEqual(fondo.leer_de_cpd(nuevo, f"{carpeta}/Back0.raw"), b"boton")
        self.assertEqual(fondo.leer_de_cpd(nuevo, "MenuBg.raw"), b"fondo")

    def test_sin_la_palabra_no_cambia_nada(self):
        self.assertEqual(fondo.sin_palabra_juegos(ui_res_con_iconos()), ui_res_con_iconos())

    def test_actualizar_la_saca_de_la_sd(self):
        with tempfile.TemporaryDirectory() as tmp:
            sd = Path(tmp) / "sd"
            (sd / "cubegm").mkdir(parents=True)
            (sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res_con_palabra_juegos())
            self.assertEqual(fondo.actualizar_sd(sd, Path(tmp) / "fondo", Path(tmp) / "respaldo"), [])
            en_sd = (sd / "cubegm" / "UI_Res.cpd").read_bytes()
            self.assertEqual(fondo.leer_de_cpd(en_sd, "09es/GameNumber.raw"), bytes(4 * 104 * 32))
            self.assertEqual((Path(tmp) / "respaldo" / "UI_Res.cpd").read_bytes(), ui_res_con_palabra_juegos())


class TestEnLaSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd, self.bib, self.respaldo = base / "sd", base / "biblioteca", base / "respaldo" / "interfaz"
        (self.sd / "cubegm").mkdir(parents=True)
        self.fabrica = cpd_de_fabrica(menu_raw())
        (self.sd / "cubegm" / "ui_mx.cpd").write_bytes(self.fabrica)
        (self.bib / "fondo").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_con_imagen_cambia_la_sd_y_guarda_el_original(self):
        (self.bib / "fondo" / "panel.png").write_bytes(png(1, 1, [(0, 255, 0, 255)]))
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(avisos, [])
        self.assertEqual((self.respaldo / "ui_mx.cpd").read_bytes(), self.fabrica)
        self.assertNotEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)
        self.assertFalse((self.sd / "cubegm" / "ui_es.cpd").exists())  # no crea los que no están

    def test_dos_veces_no_reescribe(self):
        (self.bib / "fondo" / "panel.png").write_bytes(png(1, 1, [(0, 255, 0, 255)]))
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        primera = (self.sd / "cubegm" / "ui_mx.cpd").read_bytes()
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), primera)
        self.assertEqual((self.respaldo / "ui_mx.cpd").read_bytes(), self.fabrica)  # el respaldo sigue siendo el de fábrica

    def test_sacar_la_imagen_vuelve_al_original(self):
        (self.bib / "fondo" / "panel.png").write_bytes(png(1, 1, [(0, 255, 0, 255)]))
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        (self.bib / "fondo" / "panel.png").unlink()
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)

    def test_imagen_rota_avisa_y_no_toca_la_sd(self):
        (self.bib / "fondo" / "panel.png").write_bytes(b"\xff\xd8\xff no es png")
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("panel", avisos[0])
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)

    def test_solo_fondo(self):
        (self.bib / "fondo" / "fondo.png").write_bytes(png(16, 9, [VERDE] * 144))
        self.assertEqual(fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo), [])
        raw = fondo.leer_de_cpd((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), "menu.raw")
        self.assertEqual(pixel(raw, 1000, 100), rgb565(0, 255, 0))
        self.assertEqual((self.respaldo / "ui_mx.cpd").read_bytes(), self.fabrica)

    def test_fondo_roto_avisa_y_no_toca_la_sd(self):
        (self.bib / "fondo" / "fondo.png").write_bytes(b"GIF89a")
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("fondo\\fondo", avisos[0])
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)

    def test_consolas_solo_cambia_ui_res(self):
        ui_res = ui_res_de_fabrica()
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res)
        (self.bib / "fondo" / "consolas.png").write_bytes(png(16, 9, [VERDE] * 144))
        self.assertEqual(fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo), [])
        self.assertNotEqual((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), ui_res)
        self.assertEqual((self.respaldo / "UI_Res.cpd").read_bytes(), ui_res)
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)
        self.assertFalse((self.respaldo / "ui_mx.cpd").exists())
        (self.bib / "fondo" / "consolas.png").unlink()
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), ui_res)

    def test_consolas_roto_avisa_y_no_toca_la_sd(self):
        ui_res = ui_res_de_fabrica()
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res)
        (self.bib / "fondo" / "consolas.png").write_bytes(b"no")
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("consolas", avisos[0])
        self.assertEqual((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), ui_res)

    def test_iconos_cambian_la_sd_y_sacarlos_vuelve_al_original(self):
        ui_res = ui_res_con_iconos()
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res)
        (self.bib / "fondo" / "iconos").mkdir()
        (self.bib / "fondo" / "iconos" / "psx.png").write_bytes(png(2, 2, [AZUL] * 4))
        self.assertEqual(fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo), [])
        en_sd = (self.sd / "cubegm" / "UI_Res.cpd").read_bytes()
        self.assertEqual(todo_de_un_color(fondo.leer_de_cpd(en_sd, "Big/psx.raw")), {rgb565(0, 0, 255)})
        self.assertEqual((self.respaldo / "UI_Res.cpd").read_bytes(), ui_res)
        (self.bib / "fondo" / "iconos" / "psx.png").unlink()
        fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), ui_res)

    def test_icono_con_nombre_desconocido_avisa(self):
        ui_res = ui_res_con_iconos()
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res)
        (self.bib / "fondo" / "iconos").mkdir()
        (self.bib / "fondo" / "iconos" / "playstation.png").write_bytes(png(2, 2, [AZUL] * 4))
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("iconos\\playstation", avisos[0])
        self.assertIn("psx", avisos[0])                        # sugiere los nombres que sí existen
        self.assertEqual((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), ui_res)

    def test_icono_roto_avisa_y_pone_los_demas(self):
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res_con_iconos())
        (self.bib / "fondo" / "iconos").mkdir()
        (self.bib / "fondo" / "iconos" / "psx.png").write_bytes(b"no es png")
        (self.bib / "fondo" / "iconos" / "gba.png").write_bytes(png(2, 2, [VERDE] * 4))
        avisos = fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("iconos\\psx", avisos[0])
        en_sd = (self.sd / "cubegm" / "UI_Res.cpd").read_bytes()
        self.assertEqual(todo_de_un_color(fondo.leer_de_cpd(en_sd, "Big/psx.raw")), {GRIS})
        self.assertEqual(todo_de_un_color(fondo.leer_de_cpd(en_sd, "Small/gba.raw")), {rgb565(0, 255, 0)})

    def test_ui_res_queda_en_espanol_mexicano_en_todos_los_idiomas(self):
        ui_res = ui_res_con_idiomas()
        (self.sd / "cubegm" / "UI_Res.cpd").write_bytes(ui_res)
        self.assertEqual(fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo), [])
        self.assertEqual(fondo.leer_de_cpd((self.sd / "cubegm" / "UI_Res.cpd").read_bytes(), "01ar/Title_Menu.raw"),
                         b"mexicano" * 100)
        self.assertEqual((self.respaldo / "UI_Res.cpd").read_bytes(), ui_res)

    def test_setting_xml_queda_con_un_solo_idioma(self):
        (self.sd / "cubegm" / "setting.xml").write_bytes(SETTING_FABRICA)
        self.assertEqual(fondo.fijar_idioma_sd(self.sd, self.respaldo), [])
        en_sd = (self.sd / "cubegm" / "setting.xml").read_bytes()
        self.assertEqual(en_sd.count(b"<ui"), 1)
        self.assertEqual((self.respaldo / "setting.xml").read_bytes(), SETTING_FABRICA)

    def test_setting_xml_conserva_lo_que_cambia_el_stick(self):
        (self.sd / "cubegm" / "setting.xml").write_bytes(SETTING_FABRICA)
        fondo.fijar_idioma_sd(self.sd, self.respaldo)
        con_volumen = (self.sd / "cubegm" / "setting.xml").read_bytes().replace(b'volume="8"', b'volume="3"')
        (self.sd / "cubegm" / "setting.xml").write_bytes(con_volumen)
        fondo.fijar_idioma_sd(self.sd, self.respaldo)
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), con_volumen)
        self.assertEqual((self.respaldo / "setting.xml").read_bytes(), SETTING_FABRICA)

    def test_setting_xml_sin_espanol_mexicano_avisa_y_no_lo_toca(self):
        raro = b'<config language="0" /> <ui name="06 ENGLISH US" filename="ui_en.cpd" />'
        (self.sd / "cubegm" / "setting.xml").write_bytes(raro)
        avisos = fondo.fijar_idioma_sd(self.sd, self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), raro)

    def test_sin_setting_xml_no_lo_crea(self):
        self.assertEqual(fondo.fijar_idioma_sd(self.sd, self.respaldo), [])
        self.assertFalse((self.sd / "cubegm" / "setting.xml").exists())

    def test_sin_imagen_y_sin_respaldo_no_hace_nada(self):
        self.assertEqual(fondo.actualizar_sd(self.sd, self.bib / "fondo", self.respaldo), [])
        self.assertFalse(self.respaldo.exists())
        self.assertEqual((self.sd / "cubegm" / "ui_mx.cpd").read_bytes(), self.fabrica)


if __name__ == "__main__":
    unittest.main()
