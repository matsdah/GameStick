import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import programa  # noqa: E402


def rkgame_de_fabrica() -> bytes:
    datos = bytearray(b"\x7fELF" + bytes(0x16000))
    for lugar, original in zip(programa.CONTADOR, programa.ORIGINALES):
        datos[lugar:lugar + 4] = original
    return bytes(datos)


class TestSinNumero(unittest.TestCase):
    def test_lugares_y_codigo_del_original(self):
        self.assertEqual(programa.CONTADOR, (0x13CF4, 0x1405C, 0x15EE8))
        self.assertEqual(programa.ORIGINALES, (bytes.fromhex("d1231104"), bytes.fromhex("f7221104"),
                                               bytes.fromhex("541b1104")))

    def test_cambia_solo_las_tres_llamadas(self):
        original = rkgame_de_fabrica()
        nuevo = programa.sin_numero(original)
        self.assertEqual(len(nuevo), len(original))
        distintos = [i for i in range(len(original)) if nuevo[i] != original[i]]
        self.assertEqual(distintos, [lugar + k for lugar in programa.CONTADOR for k in range(4)])
        for lugar in programa.CONTADOR:
            self.assertEqual(nuevo[lugar:lugar + 4], bytes(4))

    def test_ya_cambiado_queda_igual(self):
        cambiado = programa.sin_numero(rkgame_de_fabrica())
        self.assertEqual(programa.sin_numero(cambiado), cambiado)

    def test_programa_desconocido_no_se_toca(self):
        for datos in (b"ELF", bytes(0x16000), rkgame_de_fabrica()[:0x14000]):
            with self.assertRaises(programa.ProgramaDesconocido):
                programa.sin_numero(datos)


class TestEnLaSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd, self.respaldo = base / "sd", base / "respaldo"
        self.rkgame = self.sd / "cubegm" / "rkgame"
        self.rkgame.parent.mkdir(parents=True)
        self.rkgame.write_bytes(rkgame_de_fabrica())

    def tearDown(self):
        self._tmp.cleanup()

    def test_lo_cambia_y_guarda_el_original(self):
        self.assertEqual(programa.actualizar_sd(self.sd, self.respaldo), [])
        self.assertEqual(self.rkgame.read_bytes(), programa.sin_numero(rkgame_de_fabrica()))
        self.assertEqual((self.respaldo / "rkgame").read_bytes(), rkgame_de_fabrica())
        self.assertEqual(sorted(p.name for p in self.rkgame.parent.iterdir()), ["rkgame"])

    def test_dos_veces_no_reescribe(self):
        programa.actualizar_sd(self.sd, self.respaldo)
        antes = self.rkgame.stat().st_mtime_ns
        self.assertEqual(programa.actualizar_sd(self.sd, self.respaldo), [])
        self.assertEqual(self.rkgame.stat().st_mtime_ns, antes)

    def test_desconocido_avisa_y_no_toca(self):
        self.rkgame.write_bytes(b"otro programa")
        avisos = programa.actualizar_sd(self.sd, self.respaldo)
        self.assertEqual(len(avisos), 1)
        self.assertIn("número", avisos[0])
        self.assertEqual(self.rkgame.read_bytes(), b"otro programa")
        self.assertFalse((self.respaldo / "rkgame").exists())


if __name__ == "__main__":
    unittest.main()
