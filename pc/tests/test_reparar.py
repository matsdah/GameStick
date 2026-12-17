import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import reparar  # noqa: E402

SECTOR = 512


def tarjeta(etiqueta=b" " * 11, reservados=4, fats=2, tamano_fat=3, respaldo=2) -> bytearray:
    """Comienzo de una FAT32: sector de arranque, su copia de respaldo, FATs y algo de datos."""
    d = bytearray(range(256)) * (2 * 40)                      # 40 sectores con contenido reconocible
    arranque = bytearray(SECTOR)
    arranque[0:3] = b"\xeb\x58\x90"
    arranque[3:11] = b"MSDOS5.0"
    struct.pack_into("<HBHB", arranque, 11, SECTOR, 64, reservados, fats)
    struct.pack_into("<I", arranque, 36, tamano_fat)
    struct.pack_into("<H", arranque, 50, respaldo)
    arranque[71:82] = etiqueta
    arranque[82:90] = b"FAT32   "
    arranque[510:512] = b"\x55\xaa"
    d[0:SECTOR] = arranque
    d[respaldo * SECTOR:(respaldo + 1) * SECTOR] = arranque
    return d


class TestTablas(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_copia_arranque_y_fats(self):
        d = tarjeta()
        (self.base / "sd").write_bytes(d)
        reparar.copiar_tablas(self.base / "sd", self.base / "tablas.img")
        self.assertEqual((self.base / "tablas.img").read_bytes(), bytes(d[:(4 + 2 * 3) * SECTOR]))

    def test_no_es_fat32(self):
        (self.base / "sd").write_bytes(bytes(40 * SECTOR))
        with self.assertRaises(reparar.NoEsFAT32):
            reparar.copiar_tablas(self.base / "sd", self.base / "tablas.img")

    def test_devuelve_la_etiqueta_que_cambio_la_reparacion(self):
        # La reparación cambia la etiqueta de fábrica (11 espacios) por "NO NAME": vuelve a la de fábrica.
        d = tarjeta()
        (self.base / "sd").write_bytes(d)
        reparar.copiar_tablas(self.base / "sd", self.base / "tablas.img")
        cambiada = bytearray(d)
        for s in (0, 2):
            cambiada[s * SECTOR + 71:s * SECTOR + 82] = b"NO NAME    "
        cambiada[30 * SECTOR] ^= 0xFF                              # y algo en los datos (no se toca)
        (self.base / "sd").write_bytes(cambiada)
        reparar.devolver_etiqueta(self.base / "sd", self.base / "tablas.img")
        esperado = bytearray(d)
        esperado[30 * SECTOR] ^= 0xFF
        self.assertEqual((self.base / "sd").read_bytes(), bytes(esperado))



FABRICA = """fsck.fat 4.2 (2021-01-31)
Label '' stored in boot sector is not valid.
  Auto-removing label from boot sector.
Dirty bit is set. Fs was not properly unmounted and some data may be corrupt.
 Automatically removing dirty bit.
Free cluster summary wrong (19169 vs. really 8175)
  Auto-correcting.
There are differences between boot sector and its backup.
This is mostly harmless. Differences: (offset:original/backup)
  65:01/00
  Not automatically fixing this.
Warning: Filesystem is FAT32 according to fat_length and fat32_length fields,
  but has only 6397 clusters, less than the required minimum of 65525.
  This may lead to problems on some systems.

Leaving filesystem unchanged.
/dev/loop1: 30535 files, 468636/476811 clusters
"""
DANADA = FABRICA.replace("Leaving", """/cubegm/saves/Pokemon - Light Platinum.sav
  Contains a free cluster (12345). Assuming EOF.
/cubegm/saves/Pokemon - Light Platinum.sav
  File size is 131072 bytes, cluster chain length is 32768 bytes.
  Truncating file to 32768 bytes.

Leaving""")


class TestProblemas(unittest.TestCase):
    def test_lo_de_fabrica_no_es_problema(self):
        # Etiqueta en blanco, marca de "no se desmontó bien", contador de libres: el stick siempre los deja así.
        self.assertEqual(reparar.problemas(FABRICA), [])

    def test_archivo_danado_es_problema(self):
        self.assertEqual(reparar.problemas(DANADA), [
            "/cubegm/saves/Pokemon - Light Platinum.sav", "  Contains a free cluster (12345). Assuming EOF.",
            "/cubegm/saves/Pokemon - Light Platinum.sav", "  File size is 131072 bytes, cluster chain length is 32768 bytes.",
            "  Truncating file to 32768 bytes."])

    def test_cli_devuelve_1_si_hay_problemas(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.txt").write_text(DANADA, encoding="utf-8")
            (Path(d) / "b.txt").write_text(FABRICA, encoding="utf-8")
            self.assertEqual(reparar.main(["problemas", str(Path(d) / "a.txt")]), 1)
            self.assertEqual(reparar.main(["problemas", str(Path(d) / "b.txt")]), 0)

if __name__ == "__main__":
    unittest.main()
