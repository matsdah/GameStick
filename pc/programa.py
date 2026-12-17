"""Cambios mínimos en el programa del menú (cubegm/rkgame, ELF MIPS32 little-endian).

Debajo de cada consola el menú escribe la cantidad de juegos: main_ui hace sprintf(StrTemp, "%d", GameNumber[i])
y llama a mui_outputxy_t en tres lugares (0x413cf4, 0x41405c, 0x415ee8; el segmento de código empieza en el
byte 0 del archivo con dirección 0x400000). Esas tres llamadas (bal) se cambian por nop: el número no se
escribe y el resto queda igual. El "%d" lo usan también otras pantallas, por eso no se toca el texto.
Solo se cambia si los tres lugares tienen exactamente el código de fábrica (o ya están cambiados); el original
se guarda en <respaldo>/rkgame la primera vez.
Solo usa la biblioteca estándar (corre en Ubuntu).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

PROGRAMA = "rkgame"
CONTADOR = (0x13CF4, 0x1405C, 0x15EE8)
ORIGINALES = (bytes.fromhex("d1231104"), bytes.fromhex("f7221104"), bytes.fromhex("541b1104"))
NADA = bytes(4)                                    # nop


class ProgramaDesconocido(ValueError):
    pass


def sin_numero(datos: bytes) -> bytes:
    """El programa sin las tres llamadas que escriben la cantidad de juegos."""
    nuevo = bytearray(datos)
    for lugar, original in zip(CONTADOR, ORIGINALES):
        if datos[lugar:lugar + 4] not in (original, NADA) or datos[:4] != b"\x7fELF":
            raise ProgramaDesconocido("el programa del menú no es el que conozco")
        nuevo[lugar:lugar + 4] = NADA
    return bytes(nuevo)


def actualizar_sd(sd: Path, respaldo: Path) -> list[str]:
    """Saca de la SD el número de juegos que aparece debajo de cada consola. Devuelve avisos."""
    en_sd, respaldo = Path(sd) / "cubegm" / PROGRAMA, Path(respaldo)
    if not en_sd.is_file():
        return []
    datos = en_sd.read_bytes()
    try:
        nuevo = sin_numero(datos)
    except ProgramaDesconocido:
        return ["El programa del menú no es el de fábrica que conozco: el número de juegos debajo de cada "
                "consola queda como estaba."]
    if nuevo == datos:
        return []
    copia = respaldo / PROGRAMA
    if not copia.is_file():
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(en_sd, copia)
    temporal = en_sd.with_name(PROGRAMA + ".nuevo")
    temporal.write_bytes(nuevo)
    os.replace(temporal, en_sd)
    return []
