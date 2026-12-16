"""Pruebas del servidor NBD que presta la SD (o un archivo) al Ubuntu."""
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prestar_disco  # noqa: E402

IHAVEOPT = 0x49484156454F5054
REP_MAGIC = 0x3E889045565A9
OPT_EXPORT_NAME, OPT_ABORT, OPT_LIST, OPT_GO = 1, 2, 3, 7
REQ_MAGIC, RESP_MAGIC = 0x25609513, 0x67446698
CMD_READ, CMD_WRITE, CMD_DISC, CMD_FLUSH = 0, 1, 2, 3
TAMANO = 64 * 1024


def recibir(s, n):
    datos = b""
    while len(datos) < n:
        parte = s.recv(n - len(datos))
        if not parte:
            raise EOFError("conexión cerrada")
        datos += parte
    return datos


class ClienteNbd:
    """Cliente NBD mínimo, del lado del Ubuntu (lo que hace nbd-client)."""

    def __init__(self, s):
        self.s = s
        self.cookie = 0
        magia, opt, flags = struct.unpack(">QQH", recibir(s, 18))
        assert magia == int.from_bytes(b"NBDMAGIC", "big") and opt == IHAVEOPT, "saludo inválido"
        self.flags_servidor = flags
        s.sendall(struct.pack(">I", 3))  # FIXED_NEWSTYLE | NO_ZEROES

    def opcion(self, opt, datos=b""):
        self.s.sendall(struct.pack(">QII", IHAVEOPT, opt, len(datos)) + datos)

    def respuesta_opcion(self):
        magia, opt, tipo, largo = struct.unpack(">QIII", recibir(self.s, 20))
        assert magia == REP_MAGIC
        return opt, tipo, recibir(self.s, largo)

    def go(self):
        self.opcion(OPT_GO, struct.pack(">I", 0) + struct.pack(">H", 0))
        info = {}
        while True:
            _, tipo, datos = self.respuesta_opcion()
            if tipo == 1:  # ACK
                return info
            if tipo == 3 and struct.unpack(">H", datos[:2])[0] == 0:  # INFO_EXPORT
                info["tamano"], info["flags"] = struct.unpack(">QH", datos[2:12])
            elif tipo >= 2**31:
                raise AssertionError(f"error de opción {tipo:#x}")

    def export_name(self):
        self.opcion(OPT_EXPORT_NAME)
        tamano, flags = struct.unpack(">QH", recibir(self.s, 10))
        return {"tamano": tamano, "flags": flags}

    def pedido(self, tipo, desde=0, largo=0, datos=b""):
        self.cookie += 1
        self.s.sendall(struct.pack(">IHHQQI", REQ_MAGIC, 0, tipo, self.cookie, desde, largo) + datos)
        if tipo == CMD_DISC:
            return None, None
        magia, error, cookie = struct.unpack(">IIQ", recibir(self.s, 16))
        assert magia == RESP_MAGIC and cookie == self.cookie
        leido = recibir(self.s, largo) if tipo == CMD_READ and error == 0 else b""
        return error, leido


class TestPrestarDisco(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ruta = Path(self.dir.name) / "tarjeta.img"
        self.ruta.write_bytes(bytes(range(256)) * (TAMANO // 256))
        self.disco = prestar_disco.abrir_disco(str(self.ruta))
        self.lado_servidor, lado_cliente = socket.socketpair()
        self.hilo = threading.Thread(target=prestar_disco.servir,
                                     args=(self.lado_servidor, self.disco, TAMANO), daemon=True)
        self.hilo.start()
        lado_cliente.settimeout(5)
        self.cliente = ClienteNbd(lado_cliente)

    def tearDown(self):
        self.cliente.s.close()
        self.hilo.join(5)
        self.lado_servidor.close()
        self.disco.close()
        self.dir.cleanup()

    def test_go_informa_tamano_y_permite_flush(self):
        info = self.cliente.go()
        self.assertEqual(info["tamano"], TAMANO)
        self.assertTrue(info["flags"] & 1 and info["flags"] & 4)  # HAS_FLAGS, SEND_FLUSH
        self.assertFalse(info["flags"] & 2)  # no es solo lectura

    def test_leer_devuelve_los_bytes_del_disco(self):
        self.cliente.go()
        error, datos = self.cliente.pedido(CMD_READ, 512, 1024)
        self.assertEqual(error, 0)
        self.assertEqual(datos, (bytes(range(256)) * 4))

    def test_escribir_cambia_el_disco_y_se_lee_igual(self):
        self.cliente.go()
        nuevo = b"\xAB" * 4096
        self.assertEqual(self.cliente.pedido(CMD_WRITE, 8192, 4096, nuevo)[0], 0)
        self.assertEqual(self.cliente.pedido(CMD_FLUSH)[0], 0)
        self.assertEqual(self.cliente.pedido(CMD_READ, 8192, 4096), (0, nuevo))
        with open(self.ruta, "rb") as f:
            f.seek(8192)
            self.assertEqual(f.read(4096), nuevo)

    def test_export_name_tambien_funciona(self):
        info = self.cliente.export_name()
        self.assertEqual(info["tamano"], TAMANO)
        self.assertEqual(self.cliente.pedido(CMD_READ, 0, 4)[1], bytes([0, 1, 2, 3]))

    def test_opcion_desconocida_se_rechaza_y_sigue(self):
        self.cliente.opcion(OPT_LIST)
        _, tipo, _ = self.cliente.respuesta_opcion()
        self.assertGreaterEqual(tipo, 2**31)
        self.assertEqual(self.cliente.go()["tamano"], TAMANO)

    def test_leer_fuera_del_disco_da_error_sin_cortar(self):
        self.cliente.go()
        error, _ = self.cliente.pedido(CMD_READ, TAMANO - 512, 1024)
        self.assertNotEqual(error, 0)
        self.assertEqual(self.cliente.pedido(CMD_READ, 0, 2)[0], 0)

    def test_desconectar_termina_el_servidor(self):
        self.cliente.go()
        self.cliente.pedido(CMD_DISC)
        self.hilo.join(5)
        self.assertFalse(self.hilo.is_alive())

    def test_abort_termina_el_servidor(self):
        self.cliente.opcion(OPT_ABORT)
        self.hilo.join(5)
        self.assertFalse(self.hilo.is_alive())


class DiscoQueNoDejaEscribir:
    def leer(self, desde, largo):
        return bytes(largo)

    def escribir(self, desde, datos):
        raise PermissionError(13, "Acceso denegado")

    def vaciar(self):
        pass

    def close(self):
        pass


class TestErroresDelDisco(unittest.TestCase):
    def test_primer_error_de_escritura_se_explica_una_vez(self):
        import contextlib
        import io
        servidor, cliente_s = socket.socketpair()
        cliente_s.settimeout(5)
        errores = io.StringIO()
        with contextlib.redirect_stderr(errores):
            hilo = threading.Thread(target=prestar_disco.servir,
                                    args=(servidor, DiscoQueNoDejaEscribir(), TAMANO), daemon=True)
            hilo.start()
            cliente = ClienteNbd(cliente_s)
            cliente.go()
            self.assertNotEqual(cliente.pedido(CMD_WRITE, 4096, 512, bytes(512))[0], 0)
            self.assertNotEqual(cliente.pedido(CMD_WRITE, 8192, 512, bytes(512))[0], 0)
            self.assertEqual(cliente.pedido(CMD_READ, 0, 512)[0], 0)
            cliente.pedido(CMD_DISC)
            hilo.join(5)
        cliente_s.close()
        servidor.close()
        texto = errores.getvalue()
        self.assertIn("escribir", texto)
        self.assertIn("4096", texto)
        self.assertIn("Acceso denegado", texto)
        self.assertEqual(texto.count("No pude"), 1)


@unittest.skipUnless(sys.platform == "win32", "solo Windows")
class TestDiscoWindows(unittest.TestCase):
    """El acceso directo de Windows (el que se usa con la SD), probado sobre un archivo."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ruta = Path(self.dir.name) / "tarjeta.img"
        self.ruta.write_bytes(bytes(TAMANO))

    def tearDown(self):
        self.dir.cleanup()

    def test_abrir_disco_en_windows_usa_acceso_directo(self):
        disco = prestar_disco.abrir_disco(str(self.ruta))
        try:
            self.assertIsInstance(disco, prestar_disco.DiscoWindows)
        finally:
            disco.close()

    def test_escribe_y_lee_en_la_posicion_pedida(self):
        disco = prestar_disco.DiscoWindows(str(self.ruta))
        try:
            disco.escribir(8192, b"\x5A" * 4096)
            disco.vaciar()
            self.assertEqual(disco.leer(8192, 4096), b"\x5A" * 4096)
            self.assertEqual(disco.leer(0, 512), bytes(512))
        finally:
            disco.close()
        self.assertEqual(self.ruta.read_bytes()[8192:8192 + 4096], b"\x5A" * 4096)

    def test_error_de_windows_trae_su_codigo(self):
        with self.assertRaises(OSError) as e:
            prestar_disco.DiscoWindows(str(Path(self.dir.name) / "no-existe.img"))
        self.assertIsNotNone(e.exception.winerror)


class TestBloquearVolumenes(unittest.TestCase):
    def test_sin_volumenes_no_hace_nada(self):
        self.assertEqual(prestar_disco.bloquear_volumenes([]), [])

    @unittest.skipUnless(sys.platform == "win32", "solo Windows")
    def test_volumen_inexistente_da_error_claro(self):
        with self.assertRaises(prestar_disco.NoSePudoBloquear) as e:
            prestar_disco.bloquear_volumenes([r"\\?\Volume{00000000-0000-0000-0000-000000000000}"])
        self.assertIn("No pude", str(e.exception))

    def test_cli_acepta_varios_volumenes(self):
        a = prestar_disco.argumentos(["disco", "--puerto", "1", "--bloquear", "A", "--bloquear", "B"])
        self.assertEqual(a.bloquear, ["A", "B"])


if __name__ == "__main__":
    unittest.main()
