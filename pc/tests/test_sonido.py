import math
import struct
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sonido  # noqa: E402
from test_fondo import SETTING_FABRICA  # noqa: E402


def wav(hz, canales, bits, cuadros, formato=1, extra=b""):
    """WAV de prueba. cuadros: lista de tuplas (una muestra por canal), ya en el tipo de <bits>."""
    if formato == 3:
        empaque = {32: "<f", 64: "<d"}[bits]
        datos = b"".join(struct.pack(empaque, m) for c in cuadros for m in c)
    elif bits == 8:
        datos = bytes(m for c in cuadros for m in c)
    elif bits == 24:
        datos = b"".join(struct.pack("<i", m)[:3] for c in cuadros for m in c)
    else:
        datos = b"".join(struct.pack({16: "<h", 32: "<i"}[bits], m) for c in cuadros for m in c)
    alineado = canales * bits // 8
    fmt = struct.pack("<HHIIHH", formato, canales, hz, hz * alineado, alineado, bits)
    if formato == 0xFFFE:
        guid = struct.pack("<H", 1) + b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
        fmt += struct.pack("<HHI", 22, bits, 0) + guid
    cuerpo = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + extra
    cuerpo += b"data" + struct.pack("<I", len(datos)) + datos + (b"\0" if len(datos) % 2 else b"")
    return b"RIFF" + struct.pack("<I", len(cuerpo)) + cuerpo


def tono(hz=22050, segundos=0.1):
    n = int(hz * segundos)
    return wav(hz, 1, 16, [(int(12000 * math.sin(i / 5)),) for i in range(n)])


def cabecera(datos):
    """Lo que lee rkgame: los primeros 44 bytes, tal cual."""
    riff, _, wave, fmt, largo_fmt, pcm, canales, hz, _, _, bits, data, largo = struct.unpack(
        "<4sI4s4sIHHIIHH4sI", datos[:44])
    return dict(riff=riff, wave=wave, fmt=fmt, largo_fmt=largo_fmt, pcm=pcm, canales=canales, hz=hz, bits=bits,
                data=data, largo=largo)


class TestLeerWav(unittest.TestCase):
    def test_8_bits(self):
        hz, m = sonido.leer_wav(wav(11025, 1, 8, [(0,), (128,), (255,)]))
        self.assertEqual(hz, 11025)
        self.assertAlmostEqual(m[0], -1.0)
        self.assertAlmostEqual(m[1], 0.0)
        self.assertAlmostEqual(m[2], 127 / 128)

    def test_estereo_se_mezcla(self):
        _, m = sonido.leer_wav(wav(44100, 2, 16, [(16384, -16384), (16384, 16384)]))
        self.assertEqual([round(x, 3) for x in m], [0.0, 0.5])

    def test_24_bits_y_flotante(self):
        _, m24 = sonido.leer_wav(wav(48000, 1, 24, [(-8388608,), (4194304,)]))
        self.assertEqual([round(x, 3) for x in m24], [-1.0, 0.5])
        _, mf = sonido.leer_wav(wav(48000, 1, 32, [(0.25,)], formato=3))
        self.assertAlmostEqual(mf[0], 0.25)

    def test_formato_extensible(self):
        _, m = sonido.leer_wav(wav(48000, 1, 16, [(16384,)], formato=0xFFFE))
        self.assertAlmostEqual(m[0], 0.5)

    def test_otros_bloques_antes_de_los_datos(self):
        extra = b"LIST" + struct.pack("<I", 5) + b"INFOx" + b"\0"
        _, m = sonido.leer_wav(wav(22050, 1, 16, [(16384,)], extra=extra))
        self.assertAlmostEqual(m[0], 0.5)

    def test_no_es_wav(self):
        for datos in (b"ID3\x04\x00 esto es un mp3", b"RIFF\x00\x00\x00\x00AVI ", b""):
            with self.assertRaises(sonido.SonidoInvalido):
                sonido.leer_wav(datos)

    def test_comprimido_no_se_puede(self):
        with self.assertRaises(sonido.SonidoInvalido):
            sonido.leer_wav(wav(22050, 1, 16, [(0,)], formato=0x55))


class TestWavParaElStick(unittest.TestCase):
    def test_cabecera_de_44_bytes_mono_16_bits(self):
        salida = sonido.a_wav_stick(44100, [0.5] * 4410)
        c = cabecera(salida)
        self.assertEqual((c["riff"], c["wave"], c["fmt"], c["largo_fmt"], c["pcm"]), (b"RIFF", b"WAVE", b"fmt ", 16, 1))
        self.assertEqual((c["canales"], c["hz"], c["bits"], c["data"]), (1, sonido.HZ, 16, b"data"))
        self.assertEqual(c["largo"], len(salida) - 44)
        self.assertEqual(c["largo"], 2205 * 2)
        self.assertEqual(set(struct.unpack(f"<{c['largo'] // 2}h", salida[44:])), {16384})

    def test_satura_sin_dar_la_vuelta(self):
        salida = sonido.a_wav_stick(sonido.HZ, [2.0, -2.0])
        self.assertEqual(struct.unpack("<2h", salida[44:]), (32767, -32768))

    def test_silencio(self):
        s = sonido.silencio()
        self.assertEqual(cabecera(s)["hz"], sonido.HZ)
        self.assertGreater(len(s), 44)
        self.assertEqual(set(s[44:]), {0})


class TestElegirSonidos(unittest.TestCase):
    def test_cambia_los_dos_efectos_y_nada_mas(self):
        nuevo = sonido.elegir_sonidos(SETTING_FABRICA, "gs_boton1.wav", "gs_boton2.wav")
        self.assertIn(b'<effect0\nfile="gs_boton1.wav" />', nuevo)
        self.assertIn(b'<effect1 file="gs_boton2.wav" />', nuevo)
        vuelta = sonido.elegir_sonidos(nuevo, "Button1.wav", "Button1.wav")
        self.assertEqual(vuelta, SETTING_FABRICA)

    def test_sin_efectos_no_cambia(self):
        self.assertIsNone(sonido.elegir_sonidos(b"<config/>", "a.wav", "b.wav"))


FABRICA = {"Button1.wav": tono(11025), "Button2.wav": b"b2", "Button3.wav": b"b3", "Button4.wav": b"b4",
           "chord.wav": b"ch"}


class TestEnLaSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd, self.sonidos, self.respaldo = base / "sd", base / "biblioteca" / "sonidos", base / "respaldo"
        (self.sd / "cubegm").mkdir(parents=True)
        for nombre, datos in FABRICA.items():
            (self.sd / "cubegm" / nombre).write_bytes(datos)
        (self.sd / "cubegm" / "setting.xml").write_bytes(SETTING_FABRICA)
        self.sonidos.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def correr(self):
        return sonido.actualizar_sd(self.sd, self.sonidos, self.respaldo)

    def efectos(self):
        xml = (self.sd / "cubegm" / "setting.xml").read_bytes()
        return sonido.efectos(xml)

    def gs(self):
        return sorted(p.name for p in (self.sd / "cubegm").glob("gs_*"))

    def test_sin_sonidos_queda_de_fabrica_y_te_deja_los_originales(self):
        self.assertEqual(self.correr(), [])
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), SETTING_FABRICA)
        self.assertEqual(self.gs(), [])
        for nombre, datos in FABRICA.items():
            self.assertEqual((self.sonidos / "de fabrica" / nombre).read_bytes(), datos)

    def test_un_solo_sonido_suena_en_los_dos(self):
        (self.sonidos / "Boton1.WAV").write_bytes(tono(44100))
        self.assertEqual(self.correr(), [])
        self.assertEqual(self.efectos(), ("gs_boton1.wav", "gs_boton1.wav"))
        c = cabecera((self.sd / "cubegm" / "gs_boton1.wav").read_bytes())
        self.assertEqual((c["hz"], c["bits"], c["canales"]), (sonido.HZ, 16, 1))
        self.assertEqual((self.respaldo / "setting.xml").read_bytes(), SETTING_FABRICA)

    def test_dos_sonidos(self):
        (self.sonidos / "boton1.wav").write_bytes(tono())
        (self.sonidos / "botón2.wav").write_bytes(tono(48000))
        self.assertEqual(self.correr(), [])
        self.assertEqual(self.efectos(), ("gs_boton1.wav", "gs_boton2.wav"))
        self.assertEqual(self.gs(), ["gs_boton1.wav", "gs_boton2.wav"])

    def test_solo_el_segundo(self):
        (self.sonidos / "boton2.wav").write_bytes(tono())
        self.correr()
        self.assertEqual(self.efectos(), ("Button1.wav", "gs_boton2.wav"))

    def test_sin_sonido(self):
        (self.sonidos / "boton1.wav").write_bytes(tono())
        (self.sonidos / "sin sonido.txt").write_text("")
        self.assertEqual(self.correr(), [])
        self.assertEqual(self.efectos(), ("gs_silencio.wav", "gs_silencio.wav"))
        self.assertEqual(self.gs(), ["gs_silencio.wav"])

    def test_sacar_todo_vuelve_a_fabrica(self):
        (self.sonidos / "boton1.wav").write_bytes(tono())
        (self.sonidos / "boton2.wav").write_bytes(tono())
        self.correr()
        (self.sonidos / "boton1.wav").unlink()
        (self.sonidos / "boton2.wav").unlink()
        self.correr()
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), SETTING_FABRICA)
        self.assertEqual(self.gs(), [])

    def test_dos_veces_no_reescribe(self):
        (self.sonidos / "boton1.wav").write_bytes(tono())
        self.correr()
        antes = {p.name: p.stat().st_mtime_ns for p in (self.sd / "cubegm").iterdir()}
        self.assertEqual(self.correr(), [])
        despues = {p.name: p.stat().st_mtime_ns for p in (self.sd / "cubegm").iterdir()}
        self.assertEqual(antes, despues)

    def test_mp3_avisa_y_queda_de_fabrica(self):
        (self.sonidos / "boton1.mp3").write_bytes(b"ID3 mp3")
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertIn("boton1.mp3", avisos[0])
        self.assertIn("WAV", avisos[0])
        self.assertEqual(self.efectos(), ("Button1.wav", "Button1.wav"))

    def test_wav_roto_avisa_y_usa_el_otro(self):
        (self.sonidos / "boton1.wav").write_bytes(b"RIFF roto")
        (self.sonidos / "boton2.wav").write_bytes(tono())
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertIn("boton1.wav", avisos[0])
        self.assertEqual(self.efectos(), ("Button1.wav", "gs_boton2.wav"))

    def test_sonido_largo_avisa_pero_se_usa(self):
        (self.sonidos / "boton1.wav").write_bytes(tono(8000, 3))
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertIn("3", avisos[0])
        self.assertEqual(self.efectos(), ("gs_boton1.wav", "gs_boton1.wav"))

    def test_nombre_desconocido_avisa(self):
        (self.sonidos / "click.wav").write_bytes(tono())
        (self.sonidos / "desktop.ini").write_text("x")
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertIn("click.wav", avisos[0])
        self.assertIn("boton1.wav", avisos[0])

    def test_sin_carpeta_no_falla(self):
        self.sonidos.rmdir()
        self.assertEqual(self.correr(), [])
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), SETTING_FABRICA)

    def test_sin_setting_xml_no_escribe_sonidos(self):
        (self.sd / "cubegm" / "setting.xml").unlink()
        (self.sonidos / "boton1.wav").write_bytes(tono())
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertEqual(self.gs(), [])




def estereo(segundos, hz=22050, izq=8000, der=-8000):
    return wav(hz, 2, 16, [(izq, der)] * int(hz * segundos))


class TestMusica(unittest.TestCase):
    def test_formato_del_stick_pasa_tal_cual(self):
        pcm, segundos = sonido.a_pcm_musica(estereo(1))
        self.assertEqual(len(pcm), 22050 * 4)
        self.assertEqual(struct.unpack_from("<2h", pcm, 0), (8000, -8000))
        self.assertAlmostEqual(segundos, 1.0)

    def test_otros_formatos_se_convierten(self):
        pcm, segundos = sonido.a_pcm_musica(wav(44100, 1, 8, [(192,)] * 44100))
        self.assertEqual(len(pcm), 22050 * 4)
        self.assertEqual(set(struct.unpack(f"<{len(pcm) // 2}h", pcm)), {16384})
        self.assertAlmostEqual(segundos, 1.0)

    @mock.patch.object(sonido, "MUSICA_MAXIMO", 10)
    def test_larga_se_corta_con_final_suave(self):
        pcm, segundos = sonido.a_pcm_musica(estereo(sonido.MUSICA_MAXIMO + 5, hz=2000))
        self.assertAlmostEqual(segundos, sonido.MUSICA_MAXIMO + 5)
        self.assertEqual(len(pcm), sonido.HZ_MUSICA * sonido.MUSICA_MAXIMO * 4)
        muestras = struct.unpack(f"<{len(pcm) // 2}h", pcm)
        self.assertEqual(muestras[:2], (8000, -8000))                 # el principio queda igual
        self.assertEqual(muestras[-2:], (0, 0))                      # termina en silencio
        mitad = len(muestras) - int(sonido.HZ_MUSICA * sonido.FUNDIDO / 2) * 2
        self.assertTrue(3000 < muestras[mitad] < 5000, muestras[mitad])

    def test_no_es_wav(self):
        with self.assertRaises(sonido.SonidoInvalido):
            sonido.a_pcm_musica(b"ID3 mp3")

    def test_elegir_musica(self):
        con = sonido.elegir_musica(SETTING_FABRICA, "gs_musica.pcm")
        self.assertIn(b'<bgm file="gs_musica.pcm" />', con)
        self.assertEqual(sonido.elegir_musica(con, ""), SETTING_FABRICA)
        self.assertIsNone(sonido.elegir_musica(b"<config/>", "x"))


class TestMusicaEnLaSD(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.sd, self.musica, self.respaldo = base / "sd", base / "biblioteca" / "musica", base / "respaldo"
        self.convertida = base / "generado" / "musica" / "musica.wav"
        (self.sd / "cubegm").mkdir(parents=True)
        (self.sd / "cubegm" / "setting.xml").write_bytes(SETTING_FABRICA)
        (self.sd / "cubegm" / "Back_In_The_City.mp3").write_bytes(b"ID3 cancion de fabrica")
        self.musica.mkdir(parents=True)
        self.convertida.parent.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def correr(self):
        return sonido.actualizar_musica_sd(self.sd, self.convertida, self.musica, self.respaldo)

    def bgm(self):
        return sonido.musica_elegida((self.sd / "cubegm" / "setting.xml").read_bytes())

    def test_sin_cancion_queda_sin_musica_y_te_deja_la_de_fabrica(self):
        self.assertEqual(self.correr(), [])
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), SETTING_FABRICA)
        self.assertEqual((self.musica / "de fabrica" / "Back_In_The_City.mp3").read_bytes(), b"ID3 cancion de fabrica")

    def test_entra_una_cancion_de_4_39(self):
        self.assertGreaterEqual(sonido.MUSICA_MAXIMO, 4 * 60 + 39)

    def test_con_cancion(self):
        self.convertida.write_bytes(estereo(2))
        self.assertEqual(self.correr(), [])
        self.assertEqual(self.bgm(), "gs_musica.pcm")
        self.assertEqual(len((self.sd / "cubegm" / "gs_musica.pcm").read_bytes()), 2 * 22050 * 4)
        self.assertEqual((self.respaldo / "setting.xml").read_bytes(), SETTING_FABRICA)

    @mock.patch.object(sonido, "MUSICA_MAXIMO", 10)
    def test_larga_avisa_el_corte(self):
        self.convertida.write_bytes(estereo(70, hz=1000))
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertIn("dura 1:10", avisos[0])
        self.assertIn("en 0:10", avisos[0])
        self.assertEqual(self.bgm(), "gs_musica.pcm")

    def test_sacarla_vuelve_a_sin_musica(self):
        self.convertida.write_bytes(estereo(1))
        self.correr()
        self.convertida.unlink()
        self.assertEqual(self.correr(), [])
        self.assertEqual((self.sd / "cubegm" / "setting.xml").read_bytes(), SETTING_FABRICA)
        self.assertFalse((self.sd / "cubegm" / "gs_musica.pcm").exists())

    def test_convertida_rota_avisa_y_queda_sin_musica(self):
        self.convertida.write_bytes(b"RIFF roto")
        avisos = self.correr()
        self.assertEqual(len(avisos), 1)
        self.assertEqual(self.bgm(), "")

    def test_dos_veces_no_reescribe(self):
        self.convertida.write_bytes(estereo(1))
        self.correr()
        antes = {p.name: p.stat().st_mtime_ns for p in (self.sd / "cubegm").iterdir()}
        self.correr()
        self.assertEqual(antes, {p.name: p.stat().st_mtime_ns for p in (self.sd / "cubegm").iterdir()})


if __name__ == "__main__":
    unittest.main()
