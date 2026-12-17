"""Ayudas para reparar la FAT32 de la SD del stick (las usa imagen/con_sd.sh reparar, dentro de Ubuntu).
Solo usa la biblioteca estándar.

Uso:
  reparar.py tablas <dispositivo> <archivo>         copia sector de arranque, reservados y FATs a <archivo>
  reparar.py etiqueta <dispositivo> <archivo>       devuelve la etiqueta de fábrica guardada en <archivo>
  reparar.py rescatar <montaje> <dispositivo> <dir> copia en <dir> los datos crudos de las partidas que no se
                                                    pueden leer (la SD montada desde <dispositivo>)
  reparar.py problemas <informe>                    muestra los errores reales de un informe de fsck.fat
                                                    (sale con 1 si hay alguno, con 0 si está sana)

<dispositivo> es la FAT32 sola (el loop que empieza en el byte 32256 de la SD).
"""
from __future__ import annotations

import os
import re
import struct
import sys
from pathlib import Path

SECTOR = 512
ETIQUETA = slice(71, 82)       # etiqueta del volumen en el sector de arranque de una FAT32
CARPETAS_PARTIDAS = ["saves", "states"]
FIBMAP, FIGETBSZ = 1, 2
# Avisos de fsck.fat que no son daños: la SD de fábrica siempre los tiene (etiqueta en blanco, marca de
# "no se desmontó bien", contador de libres, copia del arranque apenas distinta) o son de tarjetas chicas.
INOFENSIVOS = [re.compile(p) for p in (
    r"^fsck\.fat \d", r"^Leaving filesystem unchanged", r"^/dev/\S+: \d+ files",
    r"^Label .* stored in boot sector is not valid", r"^\s+Auto-removing label from boot sector",
    r"^Dirty bit is set", r"^\s+Automatically removing dirty bit",
    r"^Free cluster summary wrong", r"^\s+Auto-correcting\.",
    r"^There are differences between boot sector and its backup", r"^This is mostly harmless",
    r"^\s+\d+:[0-9a-f]{2}/[0-9a-f]{2}", r"^\s+Not automatically fixing this",
    r"^Warning: Filesystem is FAT32 according to", r"^\s+but has only \d+ clusters",
    r"^\s+This may lead to problems on some systems",
)]


class NoEsFAT32(Exception):
    pass


def _geometria(arranque: bytes) -> tuple[int, int, int, int]:
    """(bytes por sector, sectores reservados, sector de la copia del arranque, sectores hasta los datos)."""
    if len(arranque) < SECTOR or arranque[510:512] != b"\x55\xaa" or arranque[82:87] != b"FAT32":
        raise NoEsFAT32("no es una FAT32")
    por_sector, _, reservados, fats = struct.unpack_from("<HBHB", arranque, 11)
    tamano_fat = struct.unpack_from("<I", arranque, 36)[0]
    copia = struct.unpack_from("<H", arranque, 50)[0]
    if por_sector not in (512, 1024, 2048, 4096) or not reservados or not fats or not tamano_fat:
        raise NoEsFAT32("la FAT32 tiene valores imposibles")
    return por_sector, reservados, copia, reservados + fats * tamano_fat


def problemas(informe: str) -> list[str]:
    """Las líneas de un informe de fsck.fat que hablan de daños de verdad."""
    return [linea for linea in informe.splitlines()
            if linea.strip() and not any(p.search(linea) for p in INOFENSIVOS)]


def copiar_tablas(dispositivo: Path, destino: Path) -> None:
    """Guarda todo lo que está antes de los datos: arranque, reservados y las FATs."""
    with open(dispositivo, "rb") as f:
        por_sector, _, _, hasta = _geometria(f.read(SECTOR))
        f.seek(0)
        datos = f.read(hasta * por_sector)
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    Path(destino).write_bytes(datos)


def devolver_etiqueta(dispositivo: Path, tablas: Path) -> None:
    """fsck.fat cambia la etiqueta de fábrica (11 espacios) por "NO NAME": la deja como estaba, en el
    sector de arranque y en su copia. No toca nada más."""
    guardado = Path(tablas).read_bytes()
    por_sector, reservados, copia, _ = _geometria(guardado[:SECTOR])
    etiqueta = guardado[ETIQUETA]
    with open(dispositivo, "r+b") as f:
        for sector in {0, copia} if 0 < copia < reservados else {0}:
            f.seek(sector * por_sector + ETIQUETA.start)
            if f.read(len(etiqueta)) != etiqueta:
                f.seek(sector * por_sector + ETIQUETA.start)
                f.write(etiqueta)
        f.flush()
        os.fsync(f.fileno())


def ilegibles(montaje: Path) -> list[Path]:
    """Partidas de la SD que dan error al leerlas."""
    salida = []
    for carpeta in CARPETAS_PARTIDAS:
        raiz = Path(montaje) / "cubegm" / carpeta
        for p in sorted(raiz.rglob("*")) if raiz.is_dir() else []:
            if p.is_file():
                try:
                    p.read_bytes()
                except OSError:
                    salida.append(p)
    return salida


def rescatar(montaje: Path, dispositivo: Path, destino: Path) -> list[str]:
    """Para cada partida ilegible copia, desde donde empieza en la SD, tantos bytes como dice su tamaño.
    El stick escribe los archivos seguidos, así que suele traer la partida entera aunque la FAT esté cortada."""
    import fcntl   # solo existe en Linux (corre en Ubuntu)
    montaje, destino = Path(montaje), Path(destino)
    rescatadas = []
    for p in ilegibles(montaje):
        tamano = p.stat().st_size
        fd = os.open(p, os.O_RDONLY)
        try:
            bloque = struct.unpack("i", fcntl.ioctl(fd, FIGETBSZ, struct.pack("i", 0)))[0]
            inicio = struct.unpack("i", fcntl.ioctl(fd, FIBMAP, struct.pack("i", 0)))[0]
        except OSError:
            continue
        finally:
            os.close(fd)
        if inicio <= 0:
            continue
        with open(dispositivo, "rb") as f:
            f.seek(inicio * bloque)
            datos = f.read(tamano)
        relativa = p.relative_to(montaje / "cubegm")
        salida = destino / relativa
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_bytes(datos)
        rescatadas.append(relativa.as_posix())
    return rescatadas


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 1
    comando, args = argv[0], argv[1:]
    try:
        if comando == "tablas":
            copiar_tablas(Path(args[0]), Path(args[1]))
        elif comando == "etiqueta":
            devolver_etiqueta(Path(args[0]), Path(args[1]))
        elif comando == "problemas":
            encontrados = problemas(Path(args[0]).read_text(encoding="utf-8", errors="replace"))
            for linea in encontrados:
                print(linea)
            return 1 if encontrados else 0
        elif comando == "rescatar":
            for r in rescatar(Path(args[0]), Path(args[1]), Path(args[2])):
                print(f"RESCATADA={r}")
        else:
            print(f"Comando desconocido: {comando}", file=sys.stderr)
            return 1
    except NoEsFAT32 as e:
        print(f"Error: la SD no tiene la FAT32 esperada ({e}).", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
