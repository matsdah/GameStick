import io
import json
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gamestick  # noqa: E402
from test_lista import ConBiblioteca, crear, cue  # noqa: E402

PC = Path(__file__).resolve().parents[1]


class TestGenerar(ConBiblioteca):
    def setUp(self):
        super().setUp()
        self.gen = gamestick.ruta_generado(self.bib)
        self.ajustes = self.bib.parent / "ajustes.json"

    def generar(self):
        return gamestick.generar(self.bib, self.consolas_json)

    def fileinfo(self, n=1):
        with zipfile.ZipFile(self.gen / "roms/root.dat") as z:
            return z.read(f"fileinfo.00{n}").decode("utf-8")

    def con_crash(self):
        crear(self.bib, "juegos/psx/Crash.cue", cue("Crash.bin"))
        crear(self.bib, "juegos/psx/Crash.bin")
        crear(self.bib, "portadas/psx/Crash.png", b"PNG")

    def test_ruta_generado_fuera_de_la_biblioteca(self):
        self.assertEqual(self.gen, self.bib.parent / ".generado" / "cubegm")

    def test_gamelist_formato_de_fabrica(self):
        self.con_crash()
        cantidad, avisos = self.generar()
        self.assertEqual((cantidad, avisos), (1, []))
        crudo = (self.gen / "roms/psx/gamelist.xml").read_bytes()
        self.assertTrue(crudo.startswith(b'\xef\xbb\xbf<?xml version="1.0"?>\r\n<gameList>\r\n\t<game>\r\n'))
        self.assertNotIn(b"\n", crudo.replace(b"\r\n", b""))
        esperado = (
            "\t\t<gameid>1</gameid>\r\n"
            "\t\t<path>./Crash.img</path>\r\n"
            "\t\t<image>./images/Crash.png</image>\r\n"
            "\t\t<video_id>9</video_id>\r\n"
            "\t\t<class_type>9</class_type>\r\n"
            "\t\t<game_type>0</game_type>\r\n"
            "\t\t<timer>psx</timer>\r\n"
            "\t\t<zh_CN>00001  Crash</zh_CN>\r\n"
            "\t\t<en_US>00001  Crash</en_US>\r\n"
            "\t\t<zh_TW>00001  Crash</zh_TW>\r\n"
            "\t\t<ko_KR>00001  Crash</ko_KR>\r\n"
            "\t\t<name>CRASHcrash</name>\r\n"
            "\t</game>\r\n"
            "</gameList>\r\n"
        )
        self.assertTrue(crudo.decode("utf-8-sig").endswith(esperado), crudo)

    def test_nombres_con_ampersand_se_escapan(self):
        crear(self.bib, "juegos/snes/Tom & Jerry.sfc")
        self.generar()
        texto = (self.gen / "roms/snes/gamelist.xml").read_text(encoding="utf-8-sig")
        self.assertIn("<path>./Tom &amp; Jerry.sfc</path>", texto)

    def test_cue_va_a_la_sd_como_img(self):
        # El menú de fábrica no abre .cue: abre la pista de datos cruda con extensión .img.
        self.con_crash()
        self.generar()
        lineas = (self.gen / "juegos.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lineas, ["juegos/psx/Crash.bin\troms/psx/Crash.img"])
        self.assertIn("psx/Crash.img\t", self.fileinfo())

    def test_bin_de_atari_7800_va_a_la_sd_como_a78(self):
        # En el menú .bin es de Mega Drive; el emulador de 7800 reconoce el juego aunque no tenga cabecera.
        crear(self.bib, "juegos/atari7800/Galaga (Europe).bin")
        cantidad, avisos = self.generar()
        self.assertEqual(cantidad, 1)
        self.assertFalse([a for a in avisos if "extensión" in a], avisos)
        lineas = (self.gen / "juegos.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lineas, ["juegos/atari7800/Galaga (Europe).bin\troms/atari7800/Galaga (Europe).a78"])
        self.assertIn("<path>./Galaga (Europe).a78</path>",
                      (self.gen / "roms/atari7800/gamelist.xml").read_text(encoding="utf-8-sig"))
        self.assertIn("atari7800/Galaga (Europe).a78\t", self.fileinfo())

    def test_cue_de_varias_pistas_usa_la_primera_y_avisa(self):
        crear(self.bib, "juegos/psx/Wipeout.cue", cue("Wipeout (Track 1).bin") + cue("Wipeout (Track 2).bin"))
        crear(self.bib, "juegos/psx/Wipeout (Track 1).bin", b"datos")
        crear(self.bib, "juegos/psx/Wipeout (Track 2).bin", b"musica")
        cantidad, avisos = self.generar()
        self.assertEqual(cantidad, 1)
        lineas = (self.gen / "juegos.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lineas, ["juegos/psx/Wipeout (Track 1).bin\troms/psx/Wipeout.img"])
        self.assertTrue(any("Wipeout" in a and "música" in a for a in avisos), avisos)

    def test_root_dat_tres_idiomas_en_orden_de_fabrica(self):
        crear(self.bib, "juegos/psx/Tekken.img")
        crear(self.bib, "juegos/gb/tetris.gb")
        crear(self.bib, "juegos/ngp/Metal Slug.ngp")
        crear(self.bib, "juegos/gb/Alleyway.gb")
        self.assertEqual(self.generar()[0], 4)
        for n in (1, 2, 3):
            self.assertEqual(self.fileinfo(n), (
                "gb/Alleyway.gb\t00001  ALLEYWAY\t00001  ALLEYWAY\t00001  Alleyway\tALLEYWAYalleyway\timages/Alleyway.png\n"
                "gb/tetris.gb\t00002  TETRIS\t00002  TETRIS\t00002  tetris\tTETRIStetris\timages/tetris.png\n"
                "ngpc/Metal Slug.ngp\t00003  METAL SLUG\t00003  METAL SLUG\t00003  Metal Slug\tMETALSLUGmetalslug\timages/Metal Slug.png\n"
                "psx/Tekken.img\t00004  TEKKEN\t00004  TEKKEN\t00004  Tekken\tTEKKENtekken\timages/Tekken.png\n"))
        with zipfile.ZipFile(self.gen / "roms/root.dat") as z:
            self.assertEqual([i.compress_type for i in z.infolist()], [zipfile.ZIP_DEFLATED] * 3)

    def test_carpetas_sin_juegos_quedan_con_lista_vacia(self):
        self.con_crash()
        self.generar()
        for carpeta in ["arcade", "gb", "ngpc", "snes"]:
            crudo = (self.gen / "roms" / carpeta / "gamelist.xml").read_bytes()
            self.assertEqual(crudo, b'\xef\xbb\xbf<?xml version="1.0"?>\r\n<gameList>\r\n</gameList>\r\n', carpeta)

    def test_portadas_y_avisos(self):
        self.con_crash()
        crear(self.bib, "juegos/snes/Sin portada.sfc")
        crear(self.bib, "portadas/snes/Huerfana.png")
        crear(self.bib, "portadas/snes/Foto.jpg")
        _, avisos = self.generar()
        self.assertEqual((self.gen / "roms/psx/images/Crash.png").read_bytes(), b"PNG")
        self.assertEqual(sorted(p.name for p in (self.gen / "roms/snes/images").iterdir()), [])
        self.assertTrue(any("Juego sin portada" in a and "Sin portada" in a for a in avisos), avisos)
        self.assertTrue(any("Portada sin juego" in a and "Huerfana" in a for a in avisos), avisos)
        self.assertTrue(any("no es PNG" in a and "Foto.jpg" in a for a in avisos), avisos)

    def test_generar_borra_lo_viejo(self):
        self.con_crash()
        self.generar()
        for p in ["juegos/psx/Crash.cue", "juegos/psx/Crash.bin", "portadas/psx/Crash.png"]:
            (self.bib / p).unlink()
        self.assertEqual(self.generar()[0], 0)
        self.assertFalse((self.gen / "roms/psx/images/Crash.png").exists())
        self.assertEqual(self.fileinfo(), "")

    def test_preparar_biblioteca(self):
        (self.bib / "LEEME.txt").write_text("mio", encoding="utf-8")
        gamestick.preparar_biblioteca(self.bib, self.consolas)
        self.assertEqual((self.bib / "LEEME.txt").read_text(encoding="utf-8"), "mio")
        for carpeta in ["juegos/ngp", "portadas/ngp", "juegos/psx", "partidas", "fondo", "iconos", "sonidos", "musica"]:
            self.assertTrue((self.bib / carpeta).is_dir(), carpeta)

    def test_preparar_biblioteca_copia_leeme(self):
        gamestick.preparar_biblioteca(self.bib, self.consolas)
        self.assertIn("Actualizar GameStick", (self.bib / "LEEME.txt").read_text(encoding="utf-8"))

    def correr_cli(self, ajustes: dict | None = None, bom: bool = False):
        texto = json.dumps(ajustes if ajustes is not None else {"biblioteca": str(self.bib)})
        self.ajustes.write_bytes((b"\xef\xbb\xbf" if bom else b"") + texto.encode("utf-8"))
        return gamestick.main(["generar", "--ajustes", str(self.ajustes), "--consolas", str(self.consolas_json)])

    def test_cli_generar_sin_contrasena(self):
        self.con_crash()
        self.assertEqual(self.correr_cli(), 0)
        self.assertTrue((self.gen / "roms/psx/gamelist.xml").exists())

    def test_cli_ajustes_viejos_con_contrasena_no_la_muestra(self):
        self.con_crash()
        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = self.correr_cli({"contrasena_menu": "secreta-123", "biblioteca": str(self.bib)}, bom=True)
        self.assertEqual(codigo, 0)
        self.assertNotIn("secreta-123", salida.getvalue())

    def test_cli_sin_biblioteca_sale_1(self):
        self.assertEqual(self.correr_cli({}), 1)
        self.assertFalse(self.gen.exists())

    def test_cli_sin_juegos_devuelve_4(self):
        self.assertEqual(self.correr_cli(), 4)

    def test_ejemplo_de_ajustes_no_pide_contrasena(self):
        ejemplo = json.loads((PC / "ajustes.example.json").read_text(encoding="utf-8"))
        self.assertEqual(set(ejemplo), {"biblioteca"})

    def test_consolas_json_real(self):
        orden, consolas = gamestick.cargar_consolas(PC / "consolas.json")
        self.assertEqual(orden[:3], ["arcade", "cps3", "mame"])
        self.assertEqual(len(orden), 23)
        for c in consolas.values():
            self.assertIn(c.carpeta, orden)
        self.assertEqual(consolas["lynx"].carpeta, "atarilynx")
        self.assertEqual((consolas["nes"].video_id, consolas["nes"].game_type), (0, 2))
        self.assertIn(".cue", consolas["psx"].extensiones)
        self.assertEqual(consolas["atari7800"].renombrar, {".bin": ".a78"})
        self.assertEqual(consolas["atari2600"].renombrar, {".bin": ".a26"})
        self.assertEqual(consolas["megadrive"].renombrar, {})

    def test_ajustes_por_defecto_fuera_de_onedrive(self):
        self.assertEqual(gamestick.AJUSTES_POR_DEFECTO, Path(r"C:\GameStick\ajustes.json"))


class TestDisco(unittest.TestCase):
    def test_cli_disco_acepta_bom_de_powershell(self):
        entrada = io.StringIO('\ufeff[{"Number": 1, "BusType": "USB", "Size": 52428800000}]')
        salida = io.StringIO()
        with mock.patch("sys.stdin", entrada), redirect_stdout(salida):
            codigo = gamestick.main(["disco"])
        self.assertEqual(codigo, 0)
        self.assertEqual(salida.getvalue().strip(), "1")

    def test_elegir_disco_descarta_ssd_externo_y_disco_de_sistema(self):
        sd = {"Number": 1, "BusType": "USB", "Size": 52428800000, "IsBoot": False, "IsSystem": False}
        ssd = {"Number": 2, "BusType": "USB", "Size": 240 * 10**9, "IsBoot": False, "IsSystem": False}
        sistema = {"Number": 3, "BusType": "USB", "Size": 64 * 10**9, "IsBoot": True, "IsSystem": True}
        self.assertIsNone(gamestick.elegir_disco([ssd]))
        self.assertEqual(gamestick.elegir_disco([sd, ssd]), 1)
        self.assertIsNone(gamestick.elegir_disco([sistema]))

    def test_elegir_disco(self):
        nvme = {"Number": 0, "BusType": "NVMe", "Size": 1000204886016}
        sd = {"Number": 1, "BusType": "USB", "Size": 52428800000}
        otro = {"Number": 2, "BusType": "USB", "Size": 32 * 2**30}
        chico = {"Number": 3, "BusType": "USB", "Size": 4 * 2**30}
        self.assertEqual(gamestick.elegir_disco([nvme, sd]), 1)
        self.assertIsNone(gamestick.elegir_disco([nvme, sd, otro]))
        self.assertIsNone(gamestick.elegir_disco([nvme, chico]))
        self.assertIsNone(gamestick.elegir_disco([]))


if __name__ == "__main__":
    unittest.main()
