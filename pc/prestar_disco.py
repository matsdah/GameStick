"""Presta un disco (la SD) o un archivo al Ubuntu de la PC usando el protocolo NBD.

Windows no puede pasarle el lector de tarjetas a WSL, así que este programa abre la SD
desde Windows y atiende los pedidos de lectura y escritura que hace nbd-client en Ubuntu.
La conexión es saliente: se conecta a 127.0.0.1:<puerto>, donde Ubuntu escucha.

Uso: py prestar_disco.py <ruta> --puerto P [--tamano BYTES] [--espera SEGUNDOS] [--bloquear VOLUMEN ...]
     <ruta> es \\\\.\\PhysicalDriveN (como administrador) o un archivo .img.
     --bloquear: unidades de Windows de esa SD (\\\\?\\Volume{...}); se bloquean y desmontan
     mientras dura el préstamo, porque Windows no deja escribir sobre una unidad montada.
"""
import argparse
import os
import socket
import struct
import sys
import time

NBDMAGIC = int.from_bytes(b"NBDMAGIC", "big")
IHAVEOPT = 0x49484156454F5054
REP_MAGIC = 0x3E889045565A9
REQ_MAGIC, RESP_MAGIC = 0x25609513, 0x67446698

FLAG_FIXED_NEWSTYLE, FLAG_NO_ZEROES = 1, 2
OPT_EXPORT_NAME, OPT_ABORT, OPT_INFO, OPT_GO = 1, 2, 6, 7
REP_ACK, REP_INFO, REP_ERR_UNSUP = 1, 3, 2**31 + 1
INFO_EXPORT, INFO_BLOCK_SIZE = 0, 3
TX_HAS_FLAGS, TX_SEND_FLUSH = 1, 4
CMD_READ, CMD_WRITE, CMD_DISC, CMD_FLUSH = 0, 1, 2, 3
EIO, EINVAL, ENOSPC = 5, 22, 28
TX_FLAGS = TX_HAS_FLAGS | TX_SEND_FLUSH


class NoSePudoBloquear(Exception):
    """Windows no soltó una unidad de la SD."""


def bloquear_volumenes(rutas, intentos=20):
    """Bloquea y desmonta cada unidad; devuelve los manejadores (cerrarlos las suelta)."""
    if not rutas:
        return []
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                    wintypes.LPVOID]
    invalido = wintypes.HANDLE(-1).value
    LOCK, DISMOUNT = 0x00090018, 0x00090020

    def control(h, codigo):
        n = wintypes.DWORD(0)
        return bool(k32.DeviceIoControl(h, codigo, None, 0, None, 0, ctypes.byref(n), None))

    manejadores = []
    try:
        for ruta in rutas:
            h = k32.CreateFileW(ruta.rstrip("\\"), 0xC0000000, 0x3, None, 3, 0, None)
            if h in (None, invalido):
                raise NoSePudoBloquear(f"No pude abrir la unidad {ruta} de la SD (error {ctypes.get_last_error()}).")
            manejadores.append(h)
            for _ in range(intentos):
                if control(h, LOCK):
                    break
                time.sleep(0.5)
            else:
                control(h, DISMOUNT)  # forzar: Windows suelta los archivos abiertos de la SD
                if not control(h, LOCK):
                    raise NoSePudoBloquear(f"No pude soltar la unidad {ruta}: cerrá las ventanas que usen la SD.")
            control(h, DISMOUNT)
            print(f"Unidad de Windows soltada mientras dura el préstamo: {ruta}", file=sys.stderr, flush=True)
        return manejadores
    except BaseException:
        for h in manejadores:
            k32.CloseHandle(h)
        raise


def soltar_volumenes(manejadores):
    if manejadores:
        import ctypes
        for h in manejadores:
            ctypes.windll.kernel32.CloseHandle(h)


class Cerrado(Exception):
    """El otro lado cerró la conexión."""


def _recibir(s, n):
    datos = bytearray(n)
    vista = memoryview(datos)
    leidos = 0
    while leidos < n:
        r = s.recv_into(vista[leidos:], n - leidos)
        if r == 0:
            raise Cerrado()
        leidos += r
    return bytes(datos)


def _responder_opcion(s, opt, tipo, datos=b""):
    s.sendall(struct.pack(">QIII", REP_MAGIC, opt, tipo, len(datos)) + datos)


def _negociar(s, tamano):
    """Saludo y opciones. Devuelve True si hay que pasar a transmisión, False si el cliente abortó."""
    s.sendall(struct.pack(">QQH", NBDMAGIC, IHAVEOPT, FLAG_FIXED_NEWSTYLE | FLAG_NO_ZEROES))
    flags_cliente = struct.unpack(">I", _recibir(s, 4))[0]
    while True:
        magia, opt, largo = struct.unpack(">QII", _recibir(s, 16))
        if magia != IHAVEOPT:
            raise Cerrado()
        datos = _recibir(s, largo) if largo else b""
        if opt == OPT_EXPORT_NAME:
            relleno = b"" if flags_cliente & FLAG_NO_ZEROES else bytes(124)
            s.sendall(struct.pack(">QH", tamano, TX_FLAGS) + relleno)
            return True
        if opt == OPT_ABORT:
            _responder_opcion(s, opt, REP_ACK)
            return False
        if opt in (OPT_INFO, OPT_GO):
            pedidos = []
            if len(datos) >= 6:
                largo_nombre = struct.unpack(">I", datos[:4])[0]
                resto = datos[4 + largo_nombre:]
                cantidad = struct.unpack(">H", resto[:2])[0]
                pedidos = [struct.unpack(">H", resto[2 + 2 * i:4 + 2 * i])[0] for i in range(cantidad)]
            _responder_opcion(s, opt, REP_INFO, struct.pack(">HQH", INFO_EXPORT, tamano, TX_FLAGS))
            if INFO_BLOCK_SIZE in pedidos:
                _responder_opcion(s, opt, REP_INFO, struct.pack(">HIII", INFO_BLOCK_SIZE, 512, 4096, 32 * 2**20))
            _responder_opcion(s, opt, REP_ACK)
            if opt == OPT_GO:
                return True
            continue
        _responder_opcion(s, opt, REP_ERR_UNSUP)


class DiscoArchivo:
    """Disco respaldado por un archivo común (Linux, pruebas)."""

    def __init__(self, ruta):
        self.f = open(ruta, "r+b", buffering=0)

    def leer(self, desde, largo):
        self.f.seek(desde)
        partes, falta = [], largo
        while falta:
            parte = self.f.read(falta)
            if not parte:
                raise OSError("lectura corta")
            partes.append(parte)
            falta -= len(parte)
        return b"".join(partes)

    def escribir(self, desde, datos):
        self.f.seek(desde)
        vista = memoryview(datos)
        while vista:
            vista = vista[self.f.write(vista):]

    def vaciar(self):
        os.fsync(self.f.fileno())

    def close(self):
        self.f.close()


class DiscoWindows:
    """Acceso directo de Windows (CreateFile/ReadFile/WriteFile), como Rufus o Etcher.

    La capa de archivos de C que usa open() devuelve errores genéricos ("Bad file descriptor")
    con \\\\.\\PhysicalDriveN; acá cada error trae su código de Windows."""

    def __init__(self, ruta):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong,
                                       ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD]
        k.ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        k.WriteFile.argtypes = [wintypes.HANDLE, wintypes.LPCVOID, wintypes.DWORD,
                                ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        k.FlushFileBuffers.argtypes = [wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k = k
        self.DWORD = wintypes.DWORD
        # GENERIC_READ|GENERIC_WRITE, compartido lectura/escritura, OPEN_EXISTING
        h = k.CreateFileW(ruta, 0xC0000000, 0x3, None, 3, 0, None)
        if h in (None, wintypes.HANDLE(-1).value):
            raise ctypes.WinError(ctypes.get_last_error())
        self.h = h

    def _ir(self, desde):
        if not self.k.SetFilePointerEx(self.h, desde, None, 0):
            raise self.ct.WinError(self.ct.get_last_error())

    def leer(self, desde, largo):
        self._ir(desde)
        buf = self.ct.create_string_buffer(largo)
        hecho = self.DWORD(0)
        if not self.k.ReadFile(self.h, buf, largo, self.ct.byref(hecho), None):
            raise self.ct.WinError(self.ct.get_last_error())
        if hecho.value != largo:
            raise OSError(f"lectura corta ({hecho.value} de {largo} bytes)")
        return buf.raw

    def escribir(self, desde, datos):
        self._ir(desde)
        hecho = self.DWORD(0)
        if not self.k.WriteFile(self.h, bytes(datos), len(datos), self.ct.byref(hecho), None):
            raise self.ct.WinError(self.ct.get_last_error())
        if hecho.value != len(datos):
            raise OSError(f"escritura corta ({hecho.value} de {len(datos)} bytes)")

    def vaciar(self):
        if not self.k.FlushFileBuffers(self.h):
            raise self.ct.WinError(self.ct.get_last_error())

    def close(self):
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None


def abrir_disco(ruta):
    return DiscoWindows(ruta) if sys.platform == "win32" else DiscoArchivo(ruta)


def servir(s, disco, tamano):
    """Atiende un cliente NBD en el socket s hasta que se desconecta."""
    avisado = set()

    def avisar(accion, desde, largo, e):
        if accion not in avisado:  # una vez por tipo: si falla todo, no inunda la pantalla
            avisado.add(accion)
            print(f"No pude {accion} la SD (posición {desde}, {largo} bytes): {e}", file=sys.stderr, flush=True)

    try:
        if not _negociar(s, tamano):
            return
        while True:
            magia, _flags, tipo, cookie, desde, largo = struct.unpack(">IHHQQI", _recibir(s, 28))
            if magia != REQ_MAGIC:
                return
            if tipo == CMD_DISC:
                return
            error, datos = 0, b""
            if tipo == CMD_READ:
                if desde + largo > tamano:
                    error = EINVAL
                else:
                    try:
                        datos = disco.leer(desde, largo)
                    except OSError as e:
                        avisar("leer", desde, largo, e)
                        error = EIO
            elif tipo == CMD_WRITE:
                carga = _recibir(s, largo)
                if desde + largo > tamano:
                    error = ENOSPC
                else:
                    try:
                        disco.escribir(desde, carga)
                    except OSError as e:
                        avisar("escribir", desde, largo, e)
                        error = EIO
            elif tipo == CMD_FLUSH:
                try:
                    disco.vaciar()
                except OSError as e:
                    avisar("vaciar el caché de", 0, 0, e)
                    error = EIO
            else:
                error = EINVAL
            s.sendall(struct.pack(">IIQ", RESP_MAGIC, error, cookie) + (datos if not error else b""))
    except (Cerrado, ConnectionError):
        return
    finally:
        try:
            disco.vaciar()
        except OSError:
            pass


def conectar(puerto, espera):
    """Se conecta a Ubuntu (127.0.0.1:puerto), reintentando hasta `espera` segundos."""
    limite = time.monotonic() + espera
    while True:
        try:
            s = socket.create_connection(("127.0.0.1", puerto), timeout=5)
            s.settimeout(None)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            return s
        except OSError:
            if time.monotonic() > limite:
                raise
            time.sleep(0.5)


def argumentos(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("ruta")
    p.add_argument("--puerto", type=int, required=True)
    p.add_argument("--tamano", type=int, help="tamaño en bytes (obligatorio para un disco)")
    p.add_argument("--espera", type=float, default=120)
    p.add_argument("--bloquear", action="append", default=[], help="unidad de Windows a soltar")
    return p.parse_args(argv)


def main(argv=None):
    a = argumentos(argv)
    tamano = a.tamano if a.tamano else os.path.getsize(a.ruta)
    try:
        manejadores = bloquear_volumenes(a.bloquear)
    except NoSePudoBloquear as e:
        print(e, file=sys.stderr)
        return 2
    try:
        try:
            disco = abrir_disco(a.ruta)
        except OSError as e:
            print(f"No pude abrir la SD: {e}", file=sys.stderr)
            return 1
        try:
            try:
                s = conectar(a.puerto, a.espera)
            except OSError:
                print("No pude conectarme con Ubuntu para prestarle la SD.", file=sys.stderr)
                return 1
            with s:
                servir(s, disco, tamano)
        finally:
            disco.close()
        return 0
    finally:
        soltar_volumenes(manejadores)


if __name__ == "__main__":
    sys.exit(main())
