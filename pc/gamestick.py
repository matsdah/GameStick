"""GameStick: a partir de la biblioteca de la PC (juegos/ y portadas/) genera lo que va en la
carpeta roms/ de la SD del stick (sistema de fábrica CubeGM): una lista gamelist.xml por consola,
el índice roms/root.dat, las portadas y juegos.tsv (qué archivo de la biblioteca va a qué lugar
de la SD). También elige qué disco es la SD.

Uso:
  gamestick.py generar [--ajustes P] [--consolas P]
  gamestick.py disco            (lee Get-Disk en JSON por stdin, imprime el número)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

AQUI = Path(__file__).resolve().parent
CARPETAS_BIBLIOTECA = ["juegos", "portadas", "partidas", "fondo", "iconos", "sonidos", "musica"]
DISCO_MIN = 8 * 2**30
DISCO_MAX = 128 * 2**30  # la SD es de 64 GB; deja afuera SSD/HDD externos de 240 GB o más
AJUSTES_POR_DEFECTO = Path(r"C:\GameStick\ajustes.json")  # fuera de OneDrive

CABECERA_GAMELIST = '\ufeff<?xml version="1.0"?>\r\n<gameList>\r\n'
CIERRE_GAMELIST = "</gameList>\r\n"
FILEINFOS = ["fileinfo.001", "fileinfo.002", "fileinfo.003"]  # chino simplificado, tradicional, coreano


@dataclass
class Consola:
    id: str
    nombre: str
    carpeta: str
    extensiones: list[str]
    video_id: int
    game_type: int
    timer: str
    renombrar: dict[str, str] = field(default_factory=dict)  # extensión en la biblioteca -> en la SD


@dataclass
class Juego:
    consola: Consola
    archivo: Path            # lo que eligió el usuario (para un juego .cue, el .cue)
    pista: Path | None = None  # juego .cue: su pista de datos (la primera)

    @property
    def nombre(self) -> str:
        return self.archivo.stem

    @property
    def origen(self) -> Path:
        """El archivo de la biblioteca que se copia a la SD."""
        return self.pista or self.archivo

    @property
    def nombre_en_sd(self) -> str:
        # El menú de fábrica no abre .cue: abre la pista de datos cruda (2352 bytes por sector) como .img.
        if self.pista:
            return f"{self.nombre}.img"
        nueva = self.consola.renombrar.get(self.archivo.suffix.lower())
        return f"{self.nombre}{nueva}" if nueva else self.archivo.name


def cargar_consolas(ruta: Path) -> tuple[list[str], dict[str, Consola]]:
    datos = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    consolas = {
        cid: Consola(id=cid, nombre=c["nombre"], carpeta=c["carpeta"],
                     extensiones=[e.lower() for e in c["extensiones"]],
                     video_id=int(c["video_id"]), game_type=int(c["game_type"]), timer=c["timer"],
                     renombrar={k.lower(): v for k, v in c.get("renombrar", {}).items()})
        for cid, c in datos["consolas"].items()
    }
    return list(datos["orden"]), consolas


def archivos_del_cue(cue: Path) -> list[str]:
    texto = cue.read_text(encoding="utf-8", errors="replace")
    return re.findall(r'^\s*FILE\s+"([^"]+)"', texto, re.MULTILINE | re.IGNORECASE)


def escanear_juegos(biblioteca: Path, consolas: dict[str, Consola]) -> tuple[list[Juego], list[str]]:
    juegos: list[Juego] = []
    avisos: list[str] = []
    raiz = Path(biblioteca) / "juegos"
    if not raiz.is_dir():
        return juegos, avisos
    for carpeta in sorted(p for p in raiz.iterdir() if p.is_dir()):
        archivos = sorted(p for p in carpeta.iterdir() if p.is_file())
        consola = consolas.get(carpeta.name)
        if consola is None:
            if archivos:
                avisos.append(f"El stick no tiene la consola de juegos/{carpeta.name}: esos juegos no se copian")
            continue
        acompanantes: set[str] = set()
        hay_cue = False
        for archivo in archivos:
            if archivo.suffix.lower() == ".cue" and ".cue" in consola.extensiones:
                hay_cue = True
                acompanantes.update(n.casefold() for n in archivos_del_cue(archivo))
        for archivo in archivos:
            sufijo = archivo.suffix.lower()
            if archivo.name.casefold() in acompanantes:
                continue
            if sufijo == ".cue" and ".cue" in consola.extensiones:
                nombres = archivos_del_cue(archivo)
                rutas = [carpeta / n for n in nombres]
                faltan = [n for n, r in zip(nombres, rutas) if not r.is_file()]
                if faltan or not nombres:
                    avisos.append(f"Al juego juegos/{carpeta.name}/{archivo.name} le falta "
                                  f"{', '.join(faltan) or 'la pista (.bin)'}: no se copia")
                    continue
                if len(nombres) > 1:
                    avisos.append(f"juegos/{carpeta.name}/{archivo.name} tiene {len(nombres)} pistas: "
                                  "en el stick se juega con la primera, sin la música del CD")
                juegos.append(Juego(consola, archivo, rutas[0]))
            elif sufijo in consola.extensiones:
                juegos.append(Juego(consola, archivo))
            elif sufijo == ".bin" and ".cue" in consola.extensiones and not hay_cue:
                avisos.append(f"Falta el .cue de juegos/{carpeta.name}/{archivo.name}: "
                              "el juego se abre desde un .cue con el mismo nombre")
            else:
                avisos.append(f"Archivo con extensión no válida para {consola.nombre}, se ignora: "
                              f"juegos/{carpeta.name}/{archivo.name}")
    return juegos, avisos


def clave_busqueda(nombre: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
    letras = re.sub(r"[^0-9A-Za-z]", "", sin_acentos)
    return letras.upper() + letras.lower()


def ordenar(juegos: list[Juego], orden: list[str]) -> list[Juego]:
    posicion = {carpeta: i for i, carpeta in enumerate(orden)}
    return sorted(juegos, key=lambda j: (posicion.get(j.consola.carpeta, len(orden)),
                                         j.nombre.casefold(), j.archivo.name))


def armar_gamelist(juegos: list[tuple[int, Juego]]) -> str:
    partes = [CABECERA_GAMELIST]
    for gid, j in juegos:
        titulo = escape(f"{gid:05d}  {j.nombre}")
        campos = [
            ("gameid", str(gid)),
            ("path", escape(f"./{j.nombre_en_sd}")),
            ("image", escape(f"./images/{j.nombre}.png")),
            ("video_id", str(j.consola.video_id)),
            ("class_type", str(j.consola.video_id)),
            ("game_type", str(j.consola.game_type)),
            ("timer", escape(j.consola.timer)),
            ("zh_CN", titulo), ("en_US", titulo), ("zh_TW", titulo), ("ko_KR", titulo),
            ("name", escape(clave_busqueda(j.nombre))),
        ]
        partes.append("\t<game>\r\n")
        partes += [f"\t\t<{k}>{v}</{k}>\r\n" for k, v in campos]
        partes.append("\t</game>\r\n")
    partes.append(CIERRE_GAMELIST)
    return "".join(partes)


def armar_fileinfo(juegos: list[tuple[int, Juego]]) -> str:
    lineas = []
    for gid, j in juegos:
        mayus = f"{gid:05d}  {j.nombre.upper()}"
        lineas.append("\t".join([f"{j.consola.carpeta}/{j.nombre_en_sd}", mayus, mayus,
                                 f"{gid:05d}  {j.nombre}", clave_busqueda(j.nombre),
                                 f"images/{j.nombre}.png"]) + "\n")
    return "".join(lineas)


def escribir_root_dat(juegos: list[tuple[int, Juego]], ruta: Path) -> None:
    texto = armar_fileinfo(juegos).encode("utf-8")
    with zipfile.ZipFile(ruta, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for nombre in FILEINFOS:
            z.writestr(nombre, texto)


def ruta_generado(biblioteca: Path) -> Path:
    return Path(biblioteca).parent / ".generado" / "cubegm"


def preparar_biblioteca(biblioteca: Path, consolas: dict[str, Consola]) -> None:
    for carpeta in CARPETAS_BIBLIOTECA:
        (biblioteca / carpeta).mkdir(parents=True, exist_ok=True)
    for cid in consolas:
        (biblioteca / "juegos" / cid).mkdir(exist_ok=True)
        (biblioteca / "portadas" / cid).mkdir(exist_ok=True)
    leeme = biblioteca / "LEEME.txt"
    if not leeme.exists():
        shutil.copyfile(AQUI / "LEEME.txt", leeme)


def copiar_portadas(juegos: list[Juego], biblioteca: Path, roms: Path) -> list[str]:
    avisos: list[str] = []
    usadas: set[Path] = set()
    for j in juegos:
        portada = biblioteca / "portadas" / j.consola.id / f"{j.nombre}.png"
        if not portada.is_file():
            avisos.append(f"Juego sin portada: juegos/{j.consola.id}/{j.archivo.name}")
            continue
        usadas.add(portada)
        shutil.copyfile(portada, roms / j.consola.carpeta / "images" / f"{j.nombre}.png")
    raiz = biblioteca / "portadas"
    if raiz.is_dir():
        for carpeta in sorted(p for p in raiz.iterdir() if p.is_dir()):
            for archivo in sorted(p for p in carpeta.iterdir() if p.is_file()):
                if archivo.suffix.lower() != ".png":
                    avisos.append(f"Portada que no es PNG, se ignora: portadas/{carpeta.name}/{archivo.name}")
                elif archivo not in usadas:
                    avisos.append(f"Portada sin juego: portadas/{carpeta.name}/{archivo.name}")
    return avisos


def generar(biblioteca: Path, consolas_json: Path) -> tuple[int, list[str]]:
    biblioteca = Path(biblioteca)
    orden, consolas = cargar_consolas(consolas_json)
    preparar_biblioteca(biblioteca, consolas)
    destino = ruta_generado(biblioteca)
    if destino.exists():
        shutil.rmtree(destino)
    roms = destino / "roms"
    for carpeta in orden:
        (roms / carpeta / "images").mkdir(parents=True)

    juegos, avisos = escanear_juegos(biblioteca, consolas)
    numerados = list(enumerate(ordenar(juegos, orden), start=1))
    for carpeta in orden:
        propios = [(gid, j) for gid, j in numerados if j.consola.carpeta == carpeta]
        with open(roms / carpeta / "gamelist.xml", "w", encoding="utf-8", newline="") as f:
            f.write(armar_gamelist(propios))
    escribir_root_dat(numerados, roms / "root.dat")
    avisos += copiar_portadas([j for _, j in numerados], biblioteca, roms)

    pares = [(j.origen.relative_to(biblioteca).as_posix(), f"roms/{j.consola.carpeta}/{j.nombre_en_sd}")
             for _, j in numerados]
    with open(destino / "juegos.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{origen}\t{dest}\n" for origen, dest in sorted(set(pares)))
    return len(numerados), avisos


def elegir_disco(discos: list[dict]) -> int | None:
    candidatos = [d for d in discos
                  if str(d.get("BusType")) == "USB"
                  and DISCO_MIN <= int(d.get("Size") or 0) <= DISCO_MAX
                  and not d.get("IsBoot") and not d.get("IsSystem")]
    return int(candidatos[0]["Number"]) if len(candidatos) == 1 else None


def _leer_ajustes(ruta: Path) -> dict | None:
    if not ruta.exists():
        shutil.copyfile(AQUI / "ajustes.example.json", ruta)
    ajustes = json.loads(ruta.read_text(encoding="utf-8-sig"))
    if not ajustes.get("biblioteca"):
        print(f"Falta \"biblioteca\" en {ruta}.")
        return None
    return ajustes


def _cmd_generar(args: argparse.Namespace) -> int:
    ajustes = _leer_ajustes(args.ajustes)
    if ajustes is None:
        return 1
    biblioteca = Path(ajustes["biblioteca"])
    cantidad, avisos = generar(biblioteca, args.consolas)
    print(f"Biblioteca: {biblioteca}")
    print(f"{cantidad} juegos para el menú del stick.")
    for aviso in avisos:
        print(f"  Aviso: {aviso}")
    return 0 if cantidad else 4  # 4: biblioteca vacía (actualizar borraría todos los juegos de la SD)


def _cmd_disco() -> int:
    texto = sys.stdin.read().lstrip("\ufeff").strip()
    datos = json.loads(texto) if texto else []
    if isinstance(datos, dict):
        datos = [datos]
    numero = elegir_disco(datos)
    if numero is None:
        print("No encontré la SD: tiene que haber exactamente un disco USB de entre 8 y 128 GB conectado.")
        return 3
    print(numero)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="GameStick")
    sub = parser.add_subparsers(dest="comando", required=True)
    gen = sub.add_parser("generar")
    gen.add_argument("--ajustes", type=Path, default=AJUSTES_POR_DEFECTO)
    gen.add_argument("--consolas", type=Path, default=AQUI / "consolas.json")
    sub.add_parser("disco")
    args = parser.parse_args(argv)
    if args.comando == "generar":
        return _cmd_generar(args)
    return _cmd_disco()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
