import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cubegm  # noqa: E402
from test_lista import crear  # noqa: E402


class TestCubeGM(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd, self.bib, self.gen = base / "sd", base / "biblioteca", base / "gen"
        crear(self.sd, "cubegm/rkgame", b"ELF")
        crear(self.sd, "cubegm/setting.xml", b"<config/>")
        crear(self.sd, "roms/psx/tekken.img", b"fabrica")
        crear(self.sd, "roms/psx/images/tekken.png", b"fab")
        crear(self.sd, "roms/psx/gamelist.xml", b"viejo")
        crear(self.sd, "roms/psx/古墓丽影.pbp", b"fabrica")
        crear(self.sd, "roms/nes/Contra.zip", b"fabrica")
        crear(self.sd, "roms/nes/gamelist.xml", b"viejo")
        crear(self.sd, "roms/root.dat", b"viejo")
        crear(self.sd, "cubegm/saves/PS/Crash.mcr", b"partida")
        crear(self.sd, "cubegm/states/PS/Crash.st0", b"estado")
        crear(self.bib, "juegos/psx/Crash.cue", b"cue")
        crear(self.bib, "juegos/psx/Crash.bin", b"bin")
        crear(self.gen, "roms/psx/gamelist.xml", b"lista psx")
        crear(self.gen, "roms/psx/images/Crash.png", b"PNG")
        crear(self.gen, "roms/nes/gamelist.xml", b"lista nes vacia")
        (self.gen / "roms/nes/images").mkdir(parents=True)
        with zipfile.ZipFile(self.gen / "roms/root.dat", "w") as z:
            for n in ("fileinfo.001", "fileinfo.002", "fileinfo.003"):
                z.writestr(n, "psx/Crash.cue\ta\tb\tc\td\te\n")
        (self.gen / "juegos.tsv").write_text(
            "juegos/psx/Crash.bin\troms/psx/Crash.bin\njuegos/psx/Crash.cue\troms/psx/Crash.cue\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def archivos(self, raiz: Path) -> list[str]:
        return sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*") if p.is_file())

    def test_sincronizar_deja_solo_la_biblioteca(self):
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        roms = [a for a in self.archivos(self.sd) if a.startswith("roms/")]
        self.assertEqual(roms, ["roms/nes/gamelist.xml", "roms/psx/Crash.bin", "roms/psx/Crash.cue",
                                "roms/psx/gamelist.xml", "roms/psx/images/Crash.png", "roms/root.dat"])
        self.assertEqual((self.sd / "roms/psx/gamelist.xml").read_bytes(), b"lista psx")
        self.assertEqual((self.sd / "roms/root.dat").read_bytes(), (self.gen / "roms/root.dat").read_bytes())
        self.assertEqual((self.sd / "roms/psx/Crash.bin").read_bytes(), b"bin")

    def test_sincronizar_no_toca_el_sistema(self):
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "cubegm/rkgame").read_bytes(), b"ELF")
        self.assertEqual((self.sd / "cubegm/setting.xml").read_bytes(), b"<config/>")
        self.assertEqual((self.sd / "cubegm/saves/PS/Crash.mcr").read_bytes(), b"partida")

    def test_sincronizar_pone_la_imagen_del_panel(self):
        from test_fondo import cpd_de_fabrica, menu_raw, png
        fabrica = cpd_de_fabrica(menu_raw())
        crear(self.sd, "cubegm/ui_mx.cpd", fabrica)
        crear(self.gen, "fondo/panel.png", png(1, 1, [(0, 255, 0, 255)]))
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertNotEqual((self.sd / "cubegm/ui_mx.cpd").read_bytes(), fabrica)
        self.assertEqual((self.bib.parent / "respaldo/interfaz/ui_mx.cpd").read_bytes(), fabrica)

    def test_sincronizar_deja_un_solo_idioma(self):
        from test_fondo import SETTING_FABRICA
        crear(self.sd, "cubegm/setting.xml", SETTING_FABRICA)
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "cubegm/setting.xml").read_bytes().count(b"<ui"), 1)
        self.assertEqual((self.bib.parent / "respaldo/interfaz/setting.xml").read_bytes(), SETTING_FABRICA)

    def test_sincronizar_cambia_el_sonido_de_los_botones(self):
        from test_fondo import SETTING_FABRICA
        from test_sonido import tono
        crear(self.sd, "cubegm/setting.xml", SETTING_FABRICA)
        crear(self.bib, "sonidos/boton1.wav", tono())
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertIn(b'file="gs_boton1.wav"', (self.sd / "cubegm/setting.xml").read_bytes())
        self.assertTrue((self.sd / "cubegm/gs_boton1.wav").is_file())

    def test_sincronizar_saca_el_numero_de_juegos(self):
        from test_programa import rkgame_de_fabrica
        import programa
        crear(self.sd, "cubegm/rkgame", rkgame_de_fabrica())
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "cubegm/rkgame").read_bytes(), programa.sin_numero(rkgame_de_fabrica()))

    def test_sincronizar_pone_la_musica_convertida(self):
        from test_fondo import SETTING_FABRICA
        from test_sonido import mp3
        crear(self.sd, "cubegm/setting.xml", SETTING_FABRICA)
        crear(self.gen, "musica/musica.mp3", mp3(1))
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertIn(b'<bgm file="gs_musica.mp3"', (self.sd / "cubegm/setting.xml").read_bytes())

    FILEINFO_FABRICA = ("20457,0,561,19,13,975,65,81,102,18,20,482,290,3935,1703,1072,1792,860,548,511,802,263,"
                        "1701,81,15")

    def test_escribe_la_cantidad_real_de_juegos(self):
        crear(self.sd, "cubegm/fileinfo", self.FILEINFO_FABRICA.encode())
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        # total, favoritos y las 23 consolas en el orden del menú (psx es la última)
        self.assertEqual((self.sd / "cubegm/fileinfo").read_text(), "1,0," + "0," * 22 + "1")
        self.assertEqual((self.bib.parent / "respaldo/interfaz/fileinfo").read_text(), self.FILEINFO_FABRICA)

    def test_cantidades_conservan_favoritos_y_cuentan_cada_consola(self):
        crear(self.sd, "cubegm/fileinfo", self.FILEINFO_FABRICA.replace("20457,0,", "20457,3,").encode())
        with zipfile.ZipFile(self.gen / "roms/root.dat", "w") as z:
            for n in ("fileinfo.001", "fileinfo.002", "fileinfo.003"):
                z.writestr(n, "psx/Crash.img\ta\nnes/Contra.nes\ta\nnes/Mario.nes\ta\ngb/Tetris.gb\ta\n")
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        valores = (self.sd / "cubegm/fileinfo").read_text().split(",")
        orden = cubegm.ORDEN_FILEINFO
        self.assertEqual(valores[:2], ["4", "3"])
        self.assertEqual({orden[i]: int(v) for i, v in enumerate(valores[2:]) if int(v)}, {"psx": 1, "nes": 2, "gb": 1})

    def test_sin_fileinfo_no_lo_crea(self):
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertFalse((self.sd / "cubegm/fileinfo").exists())

    def test_no_recopia_lo_que_no_cambio(self):
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        en_sd = self.sd / "roms/psx/Crash.bin"
        en_sd.write_bytes(b"BIN")  # mismo tamaño: si se recopiara volvería a "bin"
        t = (self.bib / "juegos/psx/Crash.bin").stat().st_mtime
        os.utime(en_sd, (t + 1, t + 1))  # FAT guarda la hora con 2 s de precisión
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual(en_sd.read_bytes(), b"BIN")

    def test_recopia_si_cambio(self):
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        (self.bib / "juegos/psx/Crash.bin").write_bytes(b"bin nuevo")
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "roms/psx/Crash.bin").read_bytes(), b"bin nuevo")

    def test_respalda_partidas_con_historial(self):
        crear(self.bib, "partidas/saves/PS/Crash.mcr", b"vieja")
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.bib / "partidas/saves/PS/Crash.mcr").read_bytes(), b"partida")
        self.assertEqual((self.bib / "partidas/states/PS/Crash.st0").read_bytes(), b"estado")
        historial = list((self.bib / "partidas-anteriores").rglob("Crash.mcr"))
        self.assertEqual([p.read_bytes() for p in historial], [b"vieja"])

    def test_partida_cambiada_con_mismo_tamano_y_hora_se_respalda(self):
        # El stick no tiene reloj: una partida nueva puede tener la misma hora que la copia de la PC.
        vieja = crear(self.bib, "partidas/saves/PS/Crash.mcr", b"PARTIDA")  # mismo tamaño que b"partida"
        t = (self.sd / "cubegm/saves/PS/Crash.mcr").stat().st_mtime
        os.utime(vieja, (t, t))
        cubegm.respaldar(self.sd, self.bib)
        self.assertEqual(vieja.read_bytes(), b"partida")
        self.assertEqual([p.read_bytes() for p in (self.bib / "partidas-anteriores").rglob("Crash.mcr")], [b"PARTIDA"])

    def _ilegible(self, nombre):
        """Como la SD dañada: leer esa partida da error de entrada/salida a mitad de camino."""
        real = cubegm.leer_partida
        def leer(ruta):
            if Path(ruta).name == nombre:
                raise OSError(5, "Input/output error")
            return real(ruta)
        return mock.patch("cubegm.leer_partida", side_effect=leer)

    def test_partida_ilegible_no_frena_las_demas(self):
        vieja = crear(self.bib, "partidas/saves/PS/Crash.mcr", b"vieja")
        with self._ilegible("Crash.mcr"), self.assertRaises(cubegm.PartidasIlegibles) as e:
            cubegm.respaldar(self.sd, self.bib)
        self.assertEqual(e.exception.rutas, ["saves/PS/Crash.mcr"])
        self.assertEqual((self.bib / "partidas/states/PS/Crash.st0").read_bytes(), b"estado")  # las demás sí
        self.assertEqual(vieja.read_bytes(), b"vieja")                     # la copia de la PC queda entera
        self.assertFalse((self.bib / "partidas-anteriores").exists())
        self.assertEqual([p.name for p in (self.bib / "partidas/saves/PS").iterdir()], ["Crash.mcr"])  # sin restos

    def test_actualizar_con_partida_ilegible_no_toca_la_sd(self):
        antes = self.archivos(self.sd)
        with self._ilegible("Crash.mcr"):
            self.assertEqual(cubegm.main(["sincronizar", str(self.sd), str(self.bib), str(self.gen)]), 9)
        self.assertEqual(self.archivos(self.sd), antes)
        self.assertEqual((self.sd / "roms/psx/gamelist.xml").read_bytes(), b"viejo")
        self.assertEqual((self.bib / "partidas/states/PS/Crash.st0").read_bytes(), b"estado")

    def test_respaldar_con_partida_ilegible_devuelve_9(self):
        with self._ilegible("Crash.mcr"):
            self.assertEqual(cubegm.main(["respaldar", str(self.sd), str(self.bib)]), 9)

    def test_partida_vacia_en_la_sd_no_pisa_la_de_la_pc(self):
        # Después de reparar la SD, una partida cortada queda en 0 bytes: no es una partida nueva.
        (self.sd / "cubegm/saves/PS/Crash.mcr").write_bytes(b"")
        buena = crear(self.bib, "partidas/saves/PS/Crash.mcr", b"partida rescatada")
        cubegm.respaldar(self.sd, self.bib)
        self.assertEqual(buena.read_bytes(), b"partida rescatada")
        self.assertFalse((self.bib / "partidas-anteriores").exists())

    def test_actualizar_devuelve_la_partida_si_en_la_sd_quedo_vacia(self):
        (self.sd / "cubegm/saves/PS/Crash.mcr").write_bytes(b"")
        crear(self.bib, "partidas/saves/PS/Crash.mcr", b"partida rescatada")
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "cubegm/saves/PS/Crash.mcr").read_bytes(), b"partida rescatada")
        self.assertEqual((self.sd / "cubegm/states/PS/Crash.st0").read_bytes(), b"estado")   # las demás no se tocan

    def test_partida_vacia_sin_copia_en_la_pc_queda_como_esta(self):
        (self.sd / "cubegm/saves/PS/Crash.mcr").write_bytes(b"")
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual((self.sd / "cubegm/saves/PS/Crash.mcr").read_bytes(), b"")

    def test_restaurar_compara_contenido(self):
        pc = crear(self.bib, "partidas/saves/PS/Crash.mcr", b"PARTIDA")
        t = (self.sd / "cubegm/saves/PS/Crash.mcr").stat().st_mtime
        os.utime(pc, (t, t))
        cubegm.restaurar(self.sd, self.bib)
        self.assertEqual((self.sd / "cubegm/saves/PS/Crash.mcr").read_bytes(), b"PARTIDA")

    def test_sin_espacio_no_borra_nada(self):
        antes = self.archivos(self.sd)
        lleno = shutil._ntuple_diskusage(10**9, 10**9, 0)
        with mock.patch("cubegm.shutil.disk_usage", return_value=lleno):
            (self.bib / "juegos/psx/Crash.bin").write_bytes(b"x" * 100_000)
            with self.assertRaises(cubegm.SinEspacio):
                cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual([a for a in self.archivos(self.sd) if a.startswith("roms/")],
                         [a for a in antes if a.startswith("roms/")])
        with mock.patch("cubegm.shutil.disk_usage", return_value=lleno):
            self.assertEqual(cubegm.main(["sincronizar", str(self.sd), str(self.bib), str(self.gen)]), 8)

    def test_espacio_liberado_por_los_de_fabrica_cuenta(self):
        (self.sd / "roms/psx/tekken.img").write_bytes(b"f" * 8_000_000)  # lo libera quitar el de fábrica
        (self.bib / "juegos/psx/Crash.bin").write_bytes(b"x" * 100_000)
        casi_lleno = shutil._ntuple_diskusage(10**9, 10**9, 50_000)
        with mock.patch("cubegm.shutil.disk_usage", return_value=casi_lleno):
            cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual(len((self.sd / "roms/psx/Crash.bin").read_bytes()), 100_000)

    def test_restaurar_devuelve_las_partidas(self):
        crear(self.bib, "partidas/saves/PS/Spyro.mcr", b"spyro")
        cubegm.restaurar(self.sd, self.bib)
        self.assertEqual((self.sd / "cubegm/saves/PS/Spyro.mcr").read_bytes(), b"spyro")

    def test_sd_sin_cubegm_no_se_toca(self):
        (self.sd / "cubegm/rkgame").unlink()
        antes = self.archivos(self.sd)
        with self.assertRaises(cubegm.NoEsCubeGM):
            cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual(self.archivos(self.sd), antes)
        self.assertEqual(cubegm.main(["sincronizar", str(self.sd), str(self.bib), str(self.gen)]), 2)

    def test_revisar(self):
        self.assertEqual(cubegm.revisar(self.sd), {"cubegm": True, "juegos": None})
        cubegm.sincronizar(self.sd, self.bib, self.gen)
        self.assertEqual(cubegm.revisar(self.sd), {"cubegm": True, "juegos": 1})

    def test_respaldar_sd_sin_cubegm_no_falla(self):
        (self.sd / "cubegm/rkgame").unlink()
        self.assertEqual(cubegm.main(["respaldar", str(self.sd), str(self.bib)]), 0)


if __name__ == "__main__":
    unittest.main()
