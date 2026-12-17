import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gamestick  # noqa: E402

CONSOLAS_JSON = {
    "orden": ["arcade", "gb", "atari7800", "ngpc", "snes", "psx"],
    "consolas": {
        "snes": {"nombre": "Super Nintendo", "carpeta": "snes", "extensiones": [".sfc", ".smc", ".zip"],
                 "video_id": 6, "game_type": 0, "timer": "snes"},
        "gb": {"nombre": "Game Boy", "carpeta": "gb", "extensiones": [".gb", ".zip"],
               "video_id": 7, "game_type": 0, "timer": "gb"},
        "ngp": {"nombre": "Neo Geo Pocket", "carpeta": "ngpc", "extensiones": [".ngp", ".ngc", ".zip"],
                "video_id": -12, "game_type": 0, "timer": "ngpc"},
        "atari7800": {"nombre": "Atari 7800", "carpeta": "atari7800", "extensiones": [".a78", ".bin", ".zip"],
                      "renombrar": {".bin": ".a78"}, "video_id": 17, "game_type": 0, "timer": "atari7800"},
        "psx": {"nombre": "PlayStation", "carpeta": "psx", "extensiones": [".cue", ".pbp", ".img", ".iso"],
                "video_id": 9, "game_type": 0, "timer": "psx"},
    },
}


def crear(base: Path, relativa: str, contenido: bytes = b"x") -> Path:
    ruta = base / relativa
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return ruta


def cue(nombre_bin: str) -> bytes:
    return f'FILE "{nombre_bin}" BINARY\r\n  TRACK 01 MODE2/2352\r\n    INDEX 01 00:00:00\r\n'.encode()


class ConBiblioteca(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.bib = Path(self._tmp.name) / "biblioteca"
        self.bib.mkdir()
        self.consolas_json = Path(self._tmp.name) / "consolas.json"
        self.consolas_json.write_text(json.dumps(CONSOLAS_JSON), encoding="utf-8")
        self.orden, self.consolas = gamestick.cargar_consolas(self.consolas_json)

    def tearDown(self):
        self._tmp.cleanup()


class TestLista(ConBiblioteca):
    def test_cargar_consolas(self):
        self.assertEqual(self.orden, ["arcade", "gb", "atari7800", "ngpc", "snes", "psx"])
        ngp = self.consolas["ngp"]
        self.assertEqual((ngp.id, ngp.carpeta, ngp.video_id, ngp.timer), ("ngp", "ngpc", -12, "ngpc"))

    def test_escanea_solo_extensiones_validas_sin_importar_mayusculas(self):
        crear(self.bib, "juegos/snes/A.SFC")
        crear(self.bib, "juegos/snes/notas.txt")
        juegos, avisos = gamestick.escanear_juegos(self.bib, self.consolas)
        self.assertEqual([j.nombre for j in juegos], ["A"])
        self.assertTrue(any("notas.txt" in a for a in avisos), avisos)

    def test_cue_lleva_sus_bin(self):
        crear(self.bib, "juegos/psx/Crash Bandicoot Collection.cue", cue("Crash Bandicoot Collection.bin"))
        crear(self.bib, "juegos/psx/Crash Bandicoot Collection.bin")
        juegos, avisos = gamestick.escanear_juegos(self.bib, self.consolas)
        self.assertEqual(avisos, [])
        self.assertEqual([j.nombre for j in juegos], ["Crash Bandicoot Collection"])
        self.assertEqual(juegos[0].origen.name, "Crash Bandicoot Collection.bin")
        self.assertEqual(juegos[0].nombre_en_sd, "Crash Bandicoot Collection.img")

    def test_cue_con_bin_faltante_avisa_y_no_entra(self):
        crear(self.bib, "juegos/psx/Spyro.cue", cue("Spyro (Track 1).bin"))
        juegos, avisos = gamestick.escanear_juegos(self.bib, self.consolas)
        self.assertEqual(juegos, [])
        self.assertTrue(any("Spyro (Track 1).bin" in a for a in avisos), avisos)

    def test_bin_suelto_avisa_que_falta_el_cue(self):
        crear(self.bib, "juegos/psx/Spyro.bin")
        juegos, avisos = gamestick.escanear_juegos(self.bib, self.consolas)
        self.assertEqual(juegos, [])
        self.assertTrue(any("Spyro.bin" in a and ".cue" in a for a in avisos), avisos)

    def test_carpeta_desconocida_vacia_no_avisa_y_con_archivos_si(self):
        (self.bib / "juegos/jaguar").mkdir(parents=True)
        crear(self.bib, "juegos/xyz/a.bin")
        juegos, avisos = gamestick.escanear_juegos(self.bib, self.consolas)
        self.assertEqual(juegos, [])
        self.assertEqual(len(avisos), 1)
        self.assertIn("xyz", avisos[0])

    def test_clave_de_busqueda(self):
        self.assertEqual(gamestick.clave_busqueda("Ñandú's Quest 2"), "NANDUSQUEST2nandusquest2")


if __name__ == "__main__":
    unittest.main()
