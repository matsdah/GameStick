import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gamestick  # noqa: E402
from test_lista import CONSOLAS_JSON, crear  # noqa: E402

LISTA = Path(".sistema/playlists/Mis juegos.lpl")
MINIATURAS = Path(".sistema/thumbnails/Mis juegos/Named_Boxarts")


class TestSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd = base / "sd"
        self.sd.mkdir()
        self.consolas_json = base / "consolas.json"
        self.consolas_json.write_text(json.dumps(CONSOLAS_JSON), encoding="utf-8")
        self.ajustes = base / "ajustes.local.json"
        self.ajustes.write_text(json.dumps({"contrasena_menu": "1234", "sd": None}), encoding="utf-8")
        _, _, self.consolas = gamestick.cargar_consolas(self.consolas_json)

    def tearDown(self):
        self._tmp.cleanup()

    def correr(self, sd):
        args = ["--ajustes", str(self.ajustes), "--consolas", str(self.consolas_json)]
        with mock.patch.object(gamestick, "buscar_sd", return_value=sd):
            return gamestick.main(args)

    def lista(self):
        return json.loads((self.sd / LISTA).read_text(encoding="utf-8"))

    def test_sin_sd_no_escribe_nada(self):
        self.assertEqual(self.correr(None), 2)
        self.assertEqual(list(self.sd.iterdir()), [])

    def test_preparar_sd_crea_estructura_y_respeta_leeme(self):
        (self.sd / "LEEME.txt").write_text("mio", encoding="utf-8")
        gamestick.preparar_sd(self.sd, self.consolas)
        self.assertEqual((self.sd / "LEEME.txt").read_text(encoding="utf-8"), "mio")
        for carpeta in ["juegos/snes", "juegos/gb", "portadas/snes", "portadas/gb", "bios",
                        "config", "config/juegos", "partidas", ".sistema"]:
            self.assertTrue((self.sd / carpeta).is_dir(), carpeta)

    def test_preparar_sd_copia_leeme_si_no_existe(self):
        gamestick.preparar_sd(self.sd, self.consolas)
        self.assertIn("GAMESTICK", (self.sd / "LEEME.txt").read_text(encoding="utf-8"))

    def test_portadas_copiadas_y_huerfanas_borradas(self):
        crear(self.sd, "juegos/snes/Tom & Jerry.sfc")
        crear(self.sd, "portadas/snes/Tom & Jerry.png", b"PNG1")
        crear(self.sd, "juegos/snes/Sin portada.sfc")
        crear(self.sd, "portadas/snes/Huerfana.png")
        crear(self.sd, MINIATURAS.as_posix() + "/Viejo.png")
        juegos, _ = gamestick.escanear_juegos(self.sd, self.consolas)
        avisos = gamestick.sincronizar_portadas(gamestick.nombres_unicos(juegos), self.sd)
        self.assertEqual((self.sd / MINIATURAS / "Tom _ Jerry.png").read_bytes(), b"PNG1")
        self.assertFalse((self.sd / MINIATURAS / "Viejo.png").exists())
        self.assertTrue(any("Sin portada" in a for a in avisos), avisos)
        self.assertTrue(any("Huerfana" in a for a in avisos), avisos)

    def test_borrar_juego_lo_quita_de_lista_y_miniatura(self):
        crear(self.sd, "juegos/snes/Contra.sfc")
        crear(self.sd, "portadas/snes/Contra.png")
        crear(self.sd, "juegos/gb/Tetris.gb")
        self.assertEqual(self.correr(self.sd), 0)
        self.assertIn("Contra", [i["label"] for i in self.lista()["items"]])
        self.assertTrue((self.sd / MINIATURAS / "Contra.png").exists())
        (self.sd / "juegos/snes/Contra.sfc").unlink()
        (self.sd / "portadas/snes/Contra.png").unlink()
        self.assertEqual(self.correr(self.sd), 0)
        self.assertEqual([i["label"] for i in self.lista()["items"]], ["Tetris"])
        self.assertFalse((self.sd / MINIATURAS / "Contra.png").exists())

    def test_cfg_con_contrasena_y_lf(self):
        self.assertEqual(self.correr(self.sd), 0)
        crudo = (self.sd / ".sistema/gamestick.cfg").read_bytes()
        self.assertIn(b'kiosk_mode_password = "1234"', crudo)
        self.assertNotIn(b"\r\n", crudo)
        self.assertNotIn(b"{contrasena}", crudo)

    def test_contrasena_sin_cambiar_no_escribe_nada(self):
        self.ajustes.write_text(json.dumps({"contrasena_menu": "cambiame", "sd": None}), encoding="utf-8")
        self.assertEqual(self.correr(self.sd), 1)
        self.assertEqual(list(self.sd.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
