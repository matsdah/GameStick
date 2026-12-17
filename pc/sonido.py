"""Sonido de los botones del menú CubeGM.

cubegm/setting.xml tiene <sound><effect0 file="Button1.wav" /><effect1 file="Button1.wav" /></sound>:
dos sonidos que rkgame carga de cubegm/ al arrancar. rkgame lee los primeros 44 bytes del WAV como una
cabecera fija (canales en 22, Hz en 24, bits en 34, largo de los datos en 40) sin buscar bloques, así que
cualquier WAV se reescribe con la cabecera mínima: PCM 16 bits, mono, 22050 Hz.

En <biblioteca>/sonidos:
- boton1.wav: suena en los dos (effect0 y effect1); boton2.wav: si está, reemplaza el segundo (effect1).
- "sin sonido.txt": silencio en los dos (un WAV en silencio; un nombre vacío haría abrir una carpeta).
- sin nada: de fábrica (Button1.wav en los dos).
En la SD se escriben cubegm/gs_boton1.wav, gs_boton2.wav o gs_silencio.wav (y se borran los que sobran).
La primera vez deja en <biblioteca>/sonidos/de fabrica una copia de los sonidos que trae el stick.
Solo usa la biblioteca estándar (corre en Ubuntu).
"""
from __future__ import annotations

import os
import re
import shutil
import struct
from pathlib import Path

HZ = 22050
LARGO_MAXIMO = 2.0                      # segundos: más largo suena raro en un botón (se usa igual, con aviso)
FABRICA = "Button1.wav"
SONIDOS_FABRICA = ("Button1.wav", "Button2.wav", "Button3.wav", "Button4.wav", "chord.wav")
CARPETA_FABRICA = "de fabrica"
CONFIGURACION = "setting.xml"
SILENCIO = "gs_silencio.wav"
PROPIOS = {"boton1": "gs_boton1.wav", "boton2": "gs_boton2.wav"}
DE_AUDIO = {".wav", ".mp3", ".ogg", ".m4a", ".wma", ".flac", ".aac", ".opus", ".aiff", ".aif"}

_EFECTO = re.compile(rb'(<effect([01])\b[^>]*?\bfile=")([^"]*)(")')


class SonidoInvalido(Exception):
    pass


# ---------- WAV ----------

def leer_wav(datos: bytes) -> tuple[int, list[float]]:
    """Devuelve (Hz, muestras en mono entre -1 y 1). Acepta PCM de 8, 16, 24 o 32 bits y flotante."""
    if len(datos) < 12 or datos[:4] != b"RIFF" or datos[8:12] != b"WAVE":
        raise SonidoInvalido("no es un archivo WAV")
    i, fmt, crudo = 12, None, None
    while i + 8 <= len(datos):
        tipo, largo = datos[i:i + 4], struct.unpack_from("<I", datos, i + 4)[0]
        cuerpo = datos[i + 8:i + 8 + largo]
        if tipo == b"fmt " and len(cuerpo) >= 16:
            fmt = struct.unpack_from("<HHIIHH", cuerpo)
            if fmt[0] == 0xFFFE and len(cuerpo) >= 26:
                fmt = (struct.unpack_from("<H", cuerpo, 24)[0],) + fmt[1:]
        elif tipo == b"data":
            crudo = cuerpo
            break
        i += 8 + largo + (largo & 1)
    if fmt is None or crudo is None:
        raise SonidoInvalido("el WAV está incompleto")
    formato, canales, hz, _, _, bits = fmt
    if canales < 1 or hz < 1000:
        raise SonidoInvalido("el WAV está dañado")
    if formato == 1 and bits in (8, 16, 24, 32):
        ancho = bits // 8
        n = len(crudo) // ancho
        if bits == 8:
            valores = [(b - 128) / 128 for b in crudo[:n]]
        elif bits == 16:
            valores = [v / 32768 for v in struct.unpack(f"<{n}h", crudo[:2 * n])]
        elif bits == 24:
            valores = [int.from_bytes(crudo[k:k + 3], "little", signed=True) / 8388608 for k in range(0, 3 * n, 3)]
        else:
            valores = [v / 2147483648 for v in struct.unpack(f"<{n}i", crudo[:4 * n])]
    elif formato == 3 and bits in (32, 64):
        n = len(crudo) // (bits // 8)
        valores = list(struct.unpack(f"<{n}{'f' if bits == 32 else 'd'}", crudo[:n * bits // 8]))
    else:
        raise SonidoInvalido("el WAV está comprimido (guardalo como WAV PCM)")
    cuadros = len(valores) // canales
    if cuadros == 0:
        raise SonidoInvalido("el WAV no tiene sonido")
    mono = [sum(valores[c * canales:(c + 1) * canales]) / canales for c in range(cuadros)]
    return hz, mono


def a_wav_stick(hz: int, muestras: list[float]) -> bytes:
    """WAV con la cabecera de 44 bytes que espera rkgame: PCM 16 bits, mono, HZ."""
    n = max(1, round(len(muestras) * HZ / hz))
    salida = []
    for k in range(n):
        pos = k * hz / HZ
        i = min(int(pos), len(muestras) - 1)
        j = min(i + 1, len(muestras) - 1)
        v = muestras[i] + (muestras[j] - muestras[i]) * (pos - i)
        salida.append(max(-32768, min(32767, round(v * 32768))))
    datos = struct.pack(f"<{n}h", *salida)
    return (b"RIFF" + struct.pack("<I", 36 + len(datos)) + b"WAVE"
            + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, HZ, HZ * 2, 2, 16)
            + b"data" + struct.pack("<I", len(datos)) + datos)


def silencio() -> bytes:
    return a_wav_stick(HZ, [0.0] * (HZ // 20))


# ---------- setting.xml ----------

def efectos(xml: bytes) -> tuple[str, str] | None:
    encontrados = {m.group(2): m.group(3).decode("utf-8", "replace") for m in _EFECTO.finditer(xml)}
    if set(encontrados) != {b"0", b"1"}:
        return None
    return encontrados[b"0"], encontrados[b"1"]


def elegir_sonidos(xml: bytes, efecto0: str, efecto1: str) -> bytes | None:
    """Pone esos archivos en <effect0> y <effect1>. None si setting.xml no los tiene."""
    if efectos(xml) is None:
        return None
    nombres = {b"0": efecto0.encode(), b"1": efecto1.encode()}
    return _EFECTO.sub(lambda m: m.group(1) + nombres[m.group(2)] + m.group(4), xml)


# ---------- en la SD ----------

def _clave(ruta: Path) -> str:
    return ruta.stem.lower().replace("ó", "o").replace("_", " ").replace(" ", "")


def _escribir(destino: Path, datos: bytes) -> None:
    if destino.is_file() and destino.read_bytes() == datos:
        return
    temporal = destino.with_name(destino.name + ".nuevo")
    temporal.write_bytes(datos)
    os.replace(temporal, destino)


def actualizar_sd(sd: Path, sonidos: Path, respaldo: Path) -> list[str]:
    """Deja los sonidos de los botones de la SD como pide la carpeta <sonidos>. Devuelve avisos."""
    cubegm, sonidos, respaldo = Path(sd) / "cubegm", Path(sonidos), Path(respaldo)
    avisos: list[str] = []
    copias = sonidos / CARPETA_FABRICA
    if sonidos.is_dir() and not copias.exists():
        presentes = [n for n in SONIDOS_FABRICA if (cubegm / n).is_file()]
        if presentes:
            copias.mkdir()
            for n in presentes:
                shutil.copyfile(cubegm / n, copias / n)

    archivos = sorted(p for p in sonidos.iterdir() if p.is_file()) if sonidos.is_dir() else []
    sin_sonido = any(_clave(p) == "sinsonido" for p in archivos)
    propios: dict[str, bytes] = {}
    for p in archivos:
        clave = _clave(p)
        if clave == "sinsonido":
            continue
        if clave not in PROPIOS:
            if p.suffix.lower() in DE_AUDIO:
                avisos.append(f"El sonido sonidos\\{p.name} no se usa: tiene que llamarse boton1.wav o boton2.wav.")
            continue
        if p.suffix.lower() != ".wav":
            avisos.append(f"El sonido sonidos\\{p.name} tiene que ser WAV: ese botón queda con el sonido de fábrica.")
            continue
        if sin_sonido:
            continue
        try:
            hz, muestras = leer_wav(p.read_bytes())
        except SonidoInvalido as e:
            avisos.append(f"No se pudo usar el sonido sonidos\\{p.name}: {e}. Ese botón queda con el sonido de fábrica.")
            continue
        largo = len(muestras) / hz
        if largo > LARGO_MAXIMO:
            avisos.append(f"El sonido sonidos\\{p.name} dura {largo:.1f} segundos: para un botón conviene que dure "
                          f"menos de {LARGO_MAXIMO:.0f}. Se usa igual.")
        propios[clave] = a_wav_stick(hz, muestras)

    if sin_sonido:
        escribir = {SILENCIO: silencio()}
        efecto0 = efecto1 = SILENCIO
    else:
        escribir = {PROPIOS[c]: datos for c, datos in propios.items()}
        efecto0 = PROPIOS["boton1"] if "boton1" in propios else FABRICA
        efecto1 = PROPIOS["boton2"] if "boton2" in propios else efecto0

    configuracion = cubegm / CONFIGURACION
    xml = configuracion.read_bytes() if configuracion.is_file() else None
    nuevo = elegir_sonidos(xml, efecto0, efecto1) if xml is not None else None
    if nuevo is None:
        if escribir:
            avisos.append("La configuración del menú no tiene los sonidos de los botones: quedan como estaban.")
        return avisos
    copia = respaldo / CONFIGURACION
    if not copia.is_file():
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(configuracion, copia)
    for nombre, datos in escribir.items():           # primero los sonidos, después setting.xml los nombra
        _escribir(cubegm / nombre, datos)
    if nuevo != xml:
        _escribir(configuracion, nuevo)
    for nombre in (SILENCIO, *PROPIOS.values()):
        if nombre not in escribir and (cubegm / nombre).is_file():
            (cubegm / nombre).unlink()
    return avisos
