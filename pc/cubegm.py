"""Aplica a la SD del stick (sistema de fábrica CubeGM, ya montada) lo que generó gamestick.py.
Corre dentro de Ubuntu sobre la FAT32 de la SD; solo usa la biblioteca estándar.

Uso:
  cubegm.py sincronizar <sd> <biblioteca> <generado> [--restaurar]
  cubegm.py respaldar <sd> <biblioteca>
  cubegm.py revisar <sd>
Sale con 2 si la SD no tiene CubeGM, con 8 si los juegos no entran y con 9 si alguna partida de la SD
no se puede leer (sistema de archivos dañado: respalda las demás y no cambia nada en la SD).

- Solo escribe en roms/, al restaurar en cubegm/saves y cubegm/states, en cubegm/fileinfo (cantidad de
  juegos por consola), en cubegm/ui_es.cpd, ui_mx.cpd y UI_Res.cpd (fondos propios y textos en
  Español (México)), en cubegm/setting.xml (un solo idioma, sonido de los botones y música) y en
  cubegm/gs_*.wav / gs_musica.mp3 (sonidos y música propios). Ver fondo.py y sonido.py; el original queda en
  <biblioteca>/../respaldo/interfaz.
- Las partidas (cubegm/saves, cubegm/states) se respaldan en <biblioteca>/partidas antes de tocar roms/;
  lo que se reemplaza en la PC queda en <biblioteca>/partidas-anteriores/<fecha>/.
"""
from __future__ import annotations

import filecmp
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

import fondo
import programa
import sonido

CARPETAS_PARTIDAS = ["saves", "states"]
TOLERANCIA_FECHA = 2  # FAT guarda la hora de modificación con 2 s de precisión
MARGEN_ESPACIO = 4 * 2**20
# cubegm/fileinfo: "total,favoritos," + cantidad de juegos de cada carpeta, en este orden (el del menú).
# Con los números de fábrica el menú muestra todas las consolas aunque no tengan juegos.
ORDEN_FILEINFO = ["arcade", "fbneo", "mame", "atari2600", "atari5200", "atari7800", "atarilynx", "cps1", "cps2",
                  "cps3", "pcengine", "nes", "nesh", "gb", "sfc", "snes", "gbc", "gba", "genesis", "gamegear",
                  "megadrive", "ngpc", "psx"]


class NoEsCubeGM(Exception):
    pass


class PartidasIlegibles(Exception):
    def __init__(self, rutas: list[str]):
        super().__init__(rutas)
        self.rutas = rutas


class SinEspacio(Exception):
    def __init__(self, faltan: int):
        super().__init__(faltan)
        self.faltan = faltan


def es_cubegm(sd: Path) -> bool:
    return (Path(sd) / "cubegm" / "rkgame").is_file()


def iguales(origen: Path, destino: Path) -> bool:
    if not destino.is_file():
        return False
    a, b = origen.stat(), destino.stat()
    return a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) <= TOLERANCIA_FECHA


def mismo_contenido(origen: Path, destino: Path) -> bool:
    # Para partidas: tienen tamaño fijo y el stick no tiene reloj, así que la fecha no alcanza.
    return (destino.is_file() and origen.stat().st_size == destino.stat().st_size
            and filecmp.cmp(origen, destino, shallow=False))


def copiar(origen: Path, destino: Path, por_contenido: bool = False) -> bool:
    """Copia si cambió; conserva la fecha. Sin copystat: FAT no acepta chmod."""
    if (mismo_contenido if por_contenido else iguales)(origen, destino):
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origen, destino)
    t = origen.stat().st_mtime
    os.utime(destino, (t, t))
    return True


def archivos_bajo(raiz: Path) -> list[Path]:
    return sorted(p for p in raiz.rglob("*") if p.is_file()) if raiz.is_dir() else []


def leer_partida(ruta: Path) -> bytes:
    return Path(ruta).read_bytes()


def respaldar(sd: Path, biblioteca: Path) -> int:
    """Copia a la PC las partidas nuevas o cambiadas. Si alguna no se puede leer (SD dañada), sigue con
    las demás, deja entera la copia que ya tenía la PC y al final lanza PartidasIlegibles."""
    sd, biblioteca = Path(sd), Path(biblioteca)
    historial = biblioteca / "partidas-anteriores" / time.strftime("%Y-%m-%d_%H%M%S")
    copiados, ilegibles = 0, []
    for carpeta in CARPETAS_PARTIDAS:
        raiz = sd / "cubegm" / carpeta
        for origen in archivos_bajo(raiz):
            relativa = Path(carpeta) / origen.relative_to(raiz)
            destino = biblioteca / "partidas" / relativa
            try:
                if mismo_contenido(origen, destino):
                    continue
                if origen.stat().st_size == 0 and destino.is_file() and destino.stat().st_size > 0:
                    continue    # cortada al reparar la SD: la buena es la de la PC (devolver_vacias)
                datos = leer_partida(origen)
            except OSError:
                ilegibles.append(relativa.as_posix())
                continue
            if destino.is_file():
                viejo = historial / relativa
                viejo.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(destino), str(viejo))
            destino.parent.mkdir(parents=True, exist_ok=True)
            temporal = destino.with_name(destino.name + ".parcial")
            temporal.write_bytes(datos)
            t = origen.stat().st_mtime
            os.utime(temporal, (t, t))
            os.replace(temporal, destino)
            copiados += 1
    if ilegibles:
        raise PartidasIlegibles(ilegibles)
    return copiados


def devolver_vacias(sd: Path, biblioteca: Path) -> int:
    """Las partidas que en la SD quedaron en 0 bytes (cortadas al reparar la FAT) vuelven desde la PC."""
    sd, biblioteca = Path(sd), Path(biblioteca)
    devueltas = 0
    for carpeta in CARPETAS_PARTIDAS:
        raiz = sd / "cubegm" / carpeta
        for en_sd in archivos_bajo(raiz):
            pc = biblioteca / "partidas" / carpeta / en_sd.relative_to(raiz)
            if en_sd.stat().st_size == 0 and pc.is_file() and pc.stat().st_size > 0:
                devueltas += copiar(pc, en_sd, por_contenido=True)
    return devueltas


def restaurar(sd: Path, biblioteca: Path) -> int:
    sd, biblioteca = Path(sd), Path(biblioteca)
    copiados = 0
    for carpeta in CARPETAS_PARTIDAS:
        raiz = biblioteca / "partidas" / carpeta
        for origen in archivos_bajo(raiz):
            copiados += copiar(origen, sd / "cubegm" / carpeta / origen.relative_to(raiz), por_contenido=True)
    return copiados


def leer_juegos_tsv(ruta: Path) -> dict[str, str]:
    """destino relativo a la SD -> origen relativo a la biblioteca"""
    pares = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.strip():
            origen, destino = linea.split("\t")
            pares[destino] = origen
    return pares


def espejar(origen: Path, destino: Path) -> None:
    """Deja en destino exactamente los archivos de origen (sin subcarpetas)."""
    destino.mkdir(parents=True, exist_ok=True)
    nombres = {p.name for p in origen.iterdir() if p.is_file()} if origen.is_dir() else set()
    for p in destino.iterdir():
        if p.is_file() and p.name not in nombres:
            p.unlink()
    for nombre in sorted(nombres):
        copiar(origen / nombre, destino / nombre)


def sincronizar(sd: Path, biblioteca: Path, generado: Path, restaurar_partidas: bool = False) -> None:
    sd, biblioteca, generado = Path(sd), Path(biblioteca), Path(generado)
    if not es_cubegm(sd):
        raise NoEsCubeGM(str(sd))
    if restaurar_partidas:
        print("Devolviendo tus partidas a la SD...")
        restaurar(sd, biblioteca)
    print("Respaldando partidas en la PC...")
    respaldar(sd, biblioteca)
    devueltas = devolver_vacias(sd, biblioteca)
    if devueltas:
        print(f"Devolviendo a la SD {devueltas} partida(s) que habían quedado vacías...")

    queridos = leer_juegos_tsv(generado / "juegos.tsv")
    carpetas = sorted(p.name for p in (generado / "roms").iterdir() if p.is_dir())
    sobrantes = [p for carpeta in carpetas if (sd / "roms" / carpeta).is_dir()
                 for p in (sd / "roms" / carpeta).iterdir()
                 if p.is_file() and p.name != "gamelist.xml" and f"roms/{carpeta}/{p.name}" not in queridos]
    revisar_espacio(sd, biblioteca, generado, queridos, sobrantes)
    print("Quitando de la SD los juegos que no están en tu biblioteca...")
    for p in sobrantes:
        p.unlink()
    print("Copiando tus juegos...")
    for destino, origen in sorted(queridos.items()):
        copiar(biblioteca / origen, sd / destino)
    print("Copiando portadas y listas...")
    for carpeta in carpetas:
        espejar(generado / "roms" / carpeta / "images", sd / "roms" / carpeta / "images")
        shutil.copyfile(generado / "roms" / carpeta / "gamelist.xml", sd / "roms" / carpeta / "gamelist.xml")
    shutil.copyfile(generado / "roms" / "root.dat", sd / "roms" / "root.dat")
    print("Actualizando la cantidad de juegos de cada consola...")
    escribir_fileinfo(sd, generado / "roms" / "root.dat", biblioteca.parent / "respaldo" / "interfaz")
    print("Revisando el fondo del menú...")
    for aviso in fondo.actualizar_sd(sd, generado / "fondo", biblioteca.parent / "respaldo" / "interfaz"):
        print(f"  Aviso: {aviso}")
    print("Dejando el menú solo en Español (México)...")
    for aviso in fondo.fijar_idioma_sd(sd, biblioteca.parent / "respaldo" / "interfaz"):
        print(f"  Aviso: {aviso}")
    print("Sacando el número de juegos de la pantalla de consolas...")
    for aviso in programa.actualizar_sd(sd, biblioteca.parent / "respaldo" / "interfaz"):
        print(f"  Aviso: {aviso}")
    print("Revisando el sonido de los botones...")
    for aviso in sonido.actualizar_sd(sd, biblioteca / "sonidos", biblioteca.parent / "respaldo" / "interfaz"):
        print(f"  Aviso: {aviso}")
    print("Revisando la música del menú...")
    for aviso in sonido.actualizar_musica_sd(sd, generado / "musica" / "musica.mp3", biblioteca / "musica",
                                             biblioteca.parent / "respaldo" / "interfaz"):
        print(f"  Aviso: {aviso}")


def escribir_fileinfo(sd: Path, root_dat: Path, respaldo: Path) -> None:
    """Escribe en cubegm/fileinfo la cantidad real de juegos de cada consola (según el índice root.dat).

    Conserva el número de favoritos. Guarda el original en <respaldo> la primera vez. Si la SD no
    tiene ese archivo, no lo crea."""
    destino = sd / "cubegm" / "fileinfo"
    if not destino.is_file():
        return
    copia = respaldo / "fileinfo"
    if not copia.is_file():
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(destino, copia)
    actual = destino.read_bytes().decode("ascii", errors="replace").strip("\x00\r\n ").split(",")
    favoritos = actual[1] if len(actual) > 1 and actual[1].strip().isdigit() else "0"
    with zipfile.ZipFile(root_dat) as z:
        texto = z.read("fileinfo.001").decode("utf-8", errors="replace")
    cantidades = {carpeta: 0 for carpeta in ORDEN_FILEINFO}
    for linea in texto.splitlines():
        carpeta = linea.split("/", 1)[0]
        if linea.strip() and carpeta in cantidades:
            cantidades[carpeta] += 1
    valores = [sum(cantidades.values()), favoritos.strip()] + [cantidades[c] for c in ORDEN_FILEINFO]
    nuevo = ",".join(str(v) for v in valores).encode("ascii")
    if destino.read_bytes() != nuevo:
        temporal = destino.with_name("fileinfo.nuevo")
        temporal.write_bytes(nuevo)
        os.replace(temporal, destino)


def revisar_espacio(sd: Path, biblioteca: Path, generado: Path, queridos: dict[str, str],
                    sobrantes: list[Path]) -> None:
    """Antes de borrar nada: ¿entran los juegos? Cuenta lo que se libera al quitar los de fábrica."""
    hace_falta = MARGEN_ESPACIO + sum(p.stat().st_size for p in (generado / "roms").rglob("*") if p.is_file())
    for destino, origen in queridos.items():
        o, d = biblioteca / origen, sd / destino
        if not iguales(o, d):
            hace_falta += o.stat().st_size - (d.stat().st_size if d.is_file() else 0)
    se_libera = sum(p.stat().st_size for p in sobrantes)
    libre = shutil.disk_usage(sd).free
    if hace_falta > libre + se_libera:
        raise SinEspacio(hace_falta - libre - se_libera)


def revisar(sd: Path) -> dict:
    sd = Path(sd)
    juegos = None
    try:
        with zipfile.ZipFile(sd / "roms" / "root.dat") as z:
            texto = z.read("fileinfo.001").decode("utf-8", errors="replace")
        juegos = sum(1 for linea in texto.splitlines() if linea.strip())
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    return {"cubegm": es_cubegm(sd), "juegos": juegos}


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    comando, args = argv[0], argv[1:]
    try:
        if comando == "sincronizar":
            sincronizar(args[0], args[1], args[2], restaurar_partidas="--restaurar" in args[3:])
            print("SINCRONIZADO")
        elif comando == "respaldar":
            if not es_cubegm(args[0]):
                print("La SD no tiene el sistema del stick: no hay partidas para respaldar.")
                return 0
            print(f"Respaldando partidas en la PC... ({respaldar(args[0], args[1])} archivos nuevos o cambiados)")
            print("RESPALDADO")
        elif comando == "revisar":
            estado = revisar(args[0])
            print(f"CUBEGM={'SI' if estado['cubegm'] else 'NO'}")
            print(f"JUEGOS={'' if estado['juegos'] is None else estado['juegos']}")
        else:
            print(f"Comando desconocido: {comando}", file=sys.stderr)
            return 1
    except PartidasIlegibles as e:
        print(f"Error: la SD tiene un error en su sistema de archivos: no se pudo leer {', '.join(e.rutas)}. "
              "Las demás partidas quedaron respaldadas en la PC y no se cambió nada en la SD.", file=sys.stderr)
        return 9
    except SinEspacio as e:
        print(f"Error: tus juegos no entran en la SD (faltan {e.faltan / 2**30:.1f} GB). "
              "No se borró nada: sacá algunos juegos de la biblioteca y volvé a intentar.", file=sys.stderr)
        return 8
    except NoEsCubeGM:
        print("Error: la SD no tiene el sistema de fábrica del stick (falta cubegm/rkgame).", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
