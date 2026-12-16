import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gamestick  # noqa: E402
from test_lista import CONSOLAS_JSON, crear  # noqa: E402

PC = Path(__file__).resolve().parents[1]
BASE_CFG = PC / "retroarch-base.cfg"
MINIATURAS = Path("thumbnails/Mis juegos/Named_Boxarts")
LISTA = Path("playlists/Mis juegos.lpl")


class TestGenerar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.bib = base / "biblioteca"
        self.bib.mkdir()
        self.gen = gamestick.ruta_generado(self.bib)
        self.consolas_json = base / "consolas.json"
        self.consolas_json.write_text(json.dumps(CONSOLAS_JSON), encoding="utf-8")
        _, _, self.consolas = gamestick.cargar_consolas(self.consolas_json)
        self.ajustes = base / "ajustes.local.json"

    def tearDown(self):
        self._tmp.cleanup()

    def generar(self):
        return gamestick.generar(self.bib, self.consolas_json, "1234", BASE_CFG)

    def etiquetas(self):
        datos = json.loads((self.gen / LISTA).read_text(encoding="utf-8"))
        return [i["label"] for i in datos["items"]]

    def test_ruta_generado_fuera_de_la_biblioteca(self):
        self.assertEqual(self.gen, self.bib.parent / ".generado" / "sistema")

    def test_generar_crea_lista_miniaturas_y_cfg(self):
        crear(self.bib, "juegos/snes/Contra.sfc")
        crear(self.bib, "portadas/snes/Contra.png", b"PNG")
        crear(self.bib, "juegos/gb/Tetris.gb")
        cantidad, _ = self.generar()
        self.assertEqual(cantidad, 2)
        self.assertEqual(self.etiquetas(), ["Contra", "Tetris"])
        self.assertEqual((self.gen / MINIATURAS / "Contra.png").read_bytes(), b"PNG")
        cfg = (self.gen / "gamestick.cfg").read_bytes()
        self.assertIn(b'kiosk_mode_password = "1234"', cfg)
        self.assertIn(b'system_directory = "/mnt/extended/gamestick/bios"', cfg)
        self.assertIn(b'playlist_directory = "/mnt/extended/gamestick/sistema/playlists"', cfg)
        self.assertNotIn(b"\r\n", cfg)
        self.assertNotIn(b"{contrasena}", cfg)

    def test_generar_borra_lo_viejo(self):
        crear(self.bib, "juegos/snes/Contra.sfc")
        crear(self.bib, "portadas/snes/Contra.png")
        crear(self.bib, "juegos/gb/Tetris.gb")
        self.generar()
        (self.bib / "juegos/snes/Contra.sfc").unlink()
        (self.bib / "portadas/snes/Contra.png").unlink()
        self.generar()
        self.assertEqual(self.etiquetas(), ["Tetris"])
        self.assertFalse((self.gen / MINIATURAS / "Contra.png").exists())

    def test_portadas_avisos(self):
        crear(self.bib, "juegos/snes/Tom & Jerry.sfc")
        crear(self.bib, "portadas/snes/Tom & Jerry.png", b"PNG1")
        crear(self.bib, "juegos/snes/Sin portada.sfc")
        crear(self.bib, "portadas/snes/Huerfana.png")
        crear(self.bib, "portadas/snes/Foto.jpg")
        _, avisos = self.generar()
        self.assertEqual((self.gen / MINIATURAS / "Tom _ Jerry.png").read_bytes(), b"PNG1")
        self.assertTrue(any("Juego sin portada" in a and "Sin portada" in a for a in avisos), avisos)
        self.assertTrue(any("Portada sin juego" in a and "Huerfana" in a for a in avisos), avisos)
        self.assertTrue(any("no es PNG" in a and "Foto.jpg" in a for a in avisos), avisos)

    def test_preparar_biblioteca_respeta_leeme(self):
        (self.bib / "LEEME.txt").write_text("mio", encoding="utf-8")
        gamestick.preparar_biblioteca(self.bib, self.consolas)
        self.assertEqual((self.bib / "LEEME.txt").read_text(encoding="utf-8"), "mio")
        for carpeta in ["juegos/snes", "juegos/gb", "portadas/snes", "portadas/gb", "bios",
                        "config", "config/juegos", "partidas"]:
            self.assertTrue((self.bib / carpeta).is_dir(), carpeta)

    def test_preparar_biblioteca_copia_leeme(self):
        gamestick.preparar_biblioteca(self.bib, self.consolas)
        self.assertIn("Actualizar GameStick", (self.bib / "LEEME.txt").read_text(encoding="utf-8"))

    def correr_cli(self, contrasena):
        self.ajustes.write_text(json.dumps({"contrasena_menu": contrasena, "biblioteca": str(self.bib)}),
                                encoding="utf-8")
        return gamestick.main(["generar", "--ajustes", str(self.ajustes), "--consolas", str(self.consolas_json)])

    def test_cli_generar(self):
        crear(self.bib, "juegos/gb/Tetris.gb")
        self.assertEqual(self.correr_cli("1234"), 0)
        self.assertEqual(self.etiquetas(), ["Tetris"])

    def test_ajustes_guardados_con_bom_del_bloc_de_notas(self):
        crear(self.bib, "juegos/gb/Tetris.gb")
        texto = json.dumps({"contrasena_menu": "1234", "biblioteca": str(self.bib)})
        self.ajustes.write_bytes(b"\xef\xbb\xbf" + texto.encode("utf-8"))
        codigo = gamestick.main(["generar", "--ajustes", str(self.ajustes), "--consolas", str(self.consolas_json)])
        self.assertEqual(codigo, 0)
        self.assertEqual(self.etiquetas(), ["Tetris"])

    def test_contrasena_sin_cambiar_sale_1_y_no_genera(self):
        self.assertEqual(self.correr_cli("cambiame"), 1)
        self.assertFalse(self.gen.exists())

    def test_cli_disco_acepta_bom_de_powershell(self):
        import io
        from contextlib import redirect_stdout
        from unittest import mock
        entrada = io.StringIO('﻿[{"Number": 1, "BusType": "USB", "Size": 52428800000}]')
        salida = io.StringIO()
        with mock.patch("sys.stdin", entrada), redirect_stdout(salida):
            codigo = gamestick.main(["disco"])
        self.assertEqual(codigo, 0)
        self.assertEqual(salida.getvalue().strip(), "1")

    def test_cfg_oculta_cargar_contenido_y_nucleos(self):
        self.generar()
        cfg = (self.gen / "gamestick.cfg").read_text(encoding="utf-8")
        for clave in ["menu_show_load_content", "menu_show_load_core", "menu_show_load_disc",
                      "menu_show_dump_disc", "menu_show_online_updater", "menu_show_core_updater"]:
            self.assertIn(f'{clave} = "false"', cfg)

    def test_cli_sin_juegos_devuelve_4(self):
        self.assertEqual(self.correr_cli("1234"), 4)
        self.assertEqual(self.etiquetas(), [])

    def test_ajustes_por_defecto_fuera_de_onedrive(self):
        self.assertEqual(gamestick.AJUSTES_POR_DEFECTO, Path(r"C:\GameStick\ajustes.json"))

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
