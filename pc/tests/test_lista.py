import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gamestick  # noqa: E402

CORE_DIR = "/usr/lib/libretro"

CONSOLAS_JSON = {
    "core_dir": CORE_DIR,
    "nombres_utf8": True,
    "consolas": {
        "snes": {"nombre": "Super Nintendo", "core": "snes9x_libretro.so", "extensiones": [".sfc", ".smc", ".zip"]},
        "gb": {"nombre": "Game Boy", "core": "gambatte_libretro.so", "extensiones": [".gb", ".zip"]},
        "psx": {"nombre": "PlayStation", "core": "mednafen_psx_libretro.so", "extensiones": [".cue", ".chd"]},
    },
}


def crear(base: Path, relativa: str, contenido: bytes = b"x") -> Path:
    ruta = base / relativa
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return ruta


class ConSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sd = Path(self._tmp.name) / "sd"
        self.sd.mkdir()
        ruta_json = Path(self._tmp.name) / "consolas.json"
        ruta_json.write_text(json.dumps(CONSOLAS_JSON), encoding="utf-8")
        self.core_dir, self.utf8, self.consolas = gamestick.cargar_consolas(ruta_json)

    def tearDown(self):
        self._tmp.cleanup()


class TestLista(ConSD):
    def test_cargar_consolas(self):
        self.assertEqual(self.core_dir, CORE_DIR)
        self.assertTrue(self.utf8)
        self.assertEqual(self.consolas["snes"].nombre, "Super Nintendo")
        self.assertEqual(self.consolas["snes"].id, "snes")

    def test_escanea_solo_extensiones_validas_sin_importar_mayusculas(self):
        crear(self.sd, "juegos/snes/A.SFC")
        crear(self.sd, "juegos/snes/notas.txt")
        juegos, avisos = gamestick.escanear_juegos(self.sd, self.consolas)
        self.assertEqual([j.etiqueta for j in juegos], ["A"])
        self.assertTrue(any("notas.txt" in a for a in avisos), avisos)

    def test_bin_de_un_cue_no_es_juego_ni_aviso(self):
        crear(self.sd, "juegos/psx/Crash Bandicoot Collection.cue")
        crear(self.sd, "juegos/psx/Crash Bandicoot Collection.bin")
        juegos, avisos = gamestick.escanear_juegos(self.sd, self.consolas)
        self.assertEqual([j.etiqueta for j in juegos], ["Crash Bandicoot Collection"])
        self.assertEqual(avisos, [])

    def test_bin_sin_cue_avisa_que_falta_el_cue(self):
        crear(self.sd, "juegos/psx/Spyro.bin")
        juegos, avisos = gamestick.escanear_juegos(self.sd, self.consolas)
        self.assertEqual(juegos, [])
        self.assertTrue(any("Spyro.bin" in a and ".cue" in a for a in avisos), avisos)

    def test_carpeta_de_consola_desconocida_avisa(self):
        crear(self.sd, "juegos/xyz/a.bin")
        juegos, avisos = gamestick.escanear_juegos(self.sd, self.consolas)
        self.assertEqual(juegos, [])
        self.assertTrue(any("xyz" in a for a in avisos), avisos)

    def test_nombres_repetidos_entre_consolas(self):
        crear(self.sd, "juegos/snes/Tetris.zip")
        crear(self.sd, "juegos/gb/Tetris.zip")
        juegos, _ = gamestick.escanear_juegos(self.sd, self.consolas)
        unicos = gamestick.nombres_unicos(juegos)
        por_consola = {j.consola.id: j.etiqueta for j in unicos}
        self.assertEqual(por_consola, {"gb": "Tetris", "snes": "Tetris (Super Nintendo)"})

    def test_miniatura_saneada(self):
        self.assertEqual(gamestick.nombre_miniatura("Tom & Jerry: Fury? <1>"), "Tom _ Jerry_ Fury_ _1_")

    def test_playlist_formato(self):
        crear(self.sd, "juegos/snes/Ñandú's Quest (Rev 1).sfc")
        crear(self.sd, "juegos/snes/zelda.sfc")
        crear(self.sd, "juegos/gb/Bomberman.gb")
        juegos, _ = gamestick.escanear_juegos(self.sd, self.consolas)
        lista = gamestick.armar_playlist(gamestick.nombres_unicos(juegos), self.sd, self.core_dir)
        self.assertEqual(lista["version"], "1.5")
        self.assertEqual(lista["default_core_path"], "")
        etiquetas = [i["label"] for i in lista["items"]]
        self.assertEqual(etiquetas, sorted(etiquetas, key=str.casefold))
        item = next(i for i in lista["items"] if i["label"].startswith("Ñandú"))
        self.assertEqual(item["path"], "/mnt/extended/gamestick/juegos/snes/Ñandú's Quest (Rev 1).sfc")
        self.assertEqual(item["label"], "Ñandú's Quest (Rev 1)")
        self.assertEqual(item["core_path"], CORE_DIR + "/snes9x_libretro.so")
        self.assertEqual(item["core_name"], "Super Nintendo")
        self.assertEqual(item["crc32"], "DETECT")
        self.assertEqual(item["db_name"], "Mis juegos.lpl")

    def test_escribir_json_lf_utf8(self):
        ruta = self.sd / "x.lpl"
        gamestick.escribir_json({"items": [{"label": "Ñandú"}]}, ruta)
        crudo = ruta.read_bytes()
        self.assertNotIn(b"\r\n", crudo)
        self.assertFalse(crudo.startswith(b"\xef\xbb\xbf"))
        self.assertIn("Ñandú".encode("utf-8"), crudo)


if __name__ == "__main__":
    unittest.main()
