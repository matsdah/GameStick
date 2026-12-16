"""GameStick: a partir de la biblioteca de la PC (juegos/ y portadas/) genera la
lista "Mis juegos" de RetroArch, sus miniaturas y la configuración, listas para
copiar a la SD. También elige qué disco es la SD.

Uso:
  gamestick.py generar [--ajustes P] [--consolas P]
  gamestick.py disco            (lee Get-Disk en JSON por stdin, imprime el número)
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CONTRASENA_EJEMPLO = "cambiame"
MONTAJE = "/mnt/extended/gamestick"
CARPETAS_BIBLIOTECA = ["juegos", "portadas", "bios", "config", "config/juegos", "partidas"]
DISCO_MIN = 8 * 2**30
DISCO_MAX = 128 * 2**30  # la SD es de 64 GB; deja afuera SSD/HDD externos de 240 GB o más
AJUSTES_POR_DEFECTO = Path(r"C:\GameStick\ajustes.json")  # fuera de OneDrive

NOMBRE_LISTA = "Mis juegos"
ARCHIVO_LISTA = NOMBRE_LISTA + ".lpl"
CARACTERES_PROHIBIDOS_MINIATURA = '&*/:`<>?\\|'


@dataclass
class Consola:
    id: str
    nombre: str
    core: str
    extensiones: list[str]


@dataclass
class Juego:
    consola: Consola
    archivo: Path
    etiqueta: str


def cargar_consolas(ruta: Path) -> tuple[str, bool, dict[str, Consola]]:
    datos = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    consolas = {
        cid: Consola(
            id=cid,
            nombre=c["nombre"],
            core=c["core"],
            extensiones=[e.lower() for e in c["extensiones"]],
        )
        for cid, c in datos["consolas"].items()
    }
    return datos["core_dir"].rstrip("/"), bool(datos["nombres_utf8"]), consolas


def escanear_juegos(sd: Path, consolas: dict[str, Consola]) -> tuple[list[Juego], list[str]]:
    juegos: list[Juego] = []
    avisos: list[str] = []
    raiz = Path(sd) / "juegos"
    if not raiz.is_dir():
        return juegos, avisos
    for carpeta in sorted(p for p in raiz.iterdir() if p.is_dir()):
        consola = consolas.get(carpeta.name)
        if consola is None:
            avisos.append(f"Carpeta de consola desconocida, se ignora: juegos/{carpeta.name}")
            continue
        archivos = sorted(p for p in carpeta.iterdir() if p.is_file())
        hay_cue = any(a.suffix.lower() == ".cue" for a in archivos)
        for archivo in archivos:
            if archivo.suffix.lower() in consola.extensiones:
                juegos.append(Juego(consola=consola, archivo=archivo, etiqueta=archivo.stem))
            elif archivo.suffix.lower() == ".bin" and ".cue" in consola.extensiones:
                if not hay_cue:  # los .bin son las pistas que el .cue nombra
                    avisos.append(f"Falta el .cue de juegos/{carpeta.name}/{archivo.name}: "
                                  "el juego se abre desde un .cue con el mismo nombre")
            else:
                avisos.append(f"Archivo con extensión no válida para {consola.nombre}, se ignora: "
                              f"juegos/{carpeta.name}/{archivo.name}")
    return juegos, avisos


def nombres_unicos(juegos: list[Juego]) -> list[Juego]:
    usados: set[str] = set()
    resultado: list[Juego] = []
    for juego in sorted(juegos, key=lambda j: (j.consola.id, j.archivo.name.casefold())):
        etiqueta = juego.etiqueta
        if etiqueta.casefold() in usados:
            etiqueta = f"{etiqueta} ({juego.consola.nombre})"
        usados.add(etiqueta.casefold())
        resultado.append(Juego(consola=juego.consola, archivo=juego.archivo, etiqueta=etiqueta))
    return resultado


def nombre_miniatura(etiqueta: str) -> str:
    return "".join("_" if c in CARACTERES_PROHIBIDOS_MINIATURA else c for c in etiqueta)


def armar_playlist(juegos: list[Juego], sd: Path, core_dir: str, montaje: str = MONTAJE) -> dict:
    items = []
    for juego in sorted(juegos, key=lambda j: j.etiqueta.casefold()):
        relativa = juego.archivo.relative_to(sd).as_posix()
        items.append({
            "path": f"{montaje.rstrip('/')}/{relativa}",
            "label": juego.etiqueta,
            "core_path": f"{core_dir.rstrip('/')}/{juego.consola.core}",
            "core_name": juego.consola.nombre,
            "crc32": "DETECT",
            "db_name": ARCHIVO_LISTA,
        })
    return {
        "version": "1.5",
        "default_core_path": "",
        "default_core_name": "",
        "label_display_mode": 0,
        "right_thumbnail_mode": 0,
        "left_thumbnail_mode": 0,
        "sort_mode": 0,
        "items": items,
    }


def escribir_json(datos: dict, ruta: Path) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write("\n")


def ruta_generado(biblioteca: Path) -> Path:
    return Path(biblioteca).parent / ".generado" / "sistema"


def preparar_biblioteca(biblioteca: Path, consolas: dict[str, Consola]) -> None:
    for carpeta in CARPETAS_BIBLIOTECA:
        (biblioteca / carpeta).mkdir(parents=True, exist_ok=True)
    for cid in consolas:
        (biblioteca / "juegos" / cid).mkdir(exist_ok=True)
        (biblioteca / "portadas" / cid).mkdir(exist_ok=True)
    leeme = biblioteca / "LEEME.txt"
    if not leeme.exists():
        shutil.copyfile(AQUI / "LEEME.txt", leeme)


def _portadas_de(carpeta: Path) -> dict[str, Path]:
    if not carpeta.is_dir():
        return {}
    return {p.stem: p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() == ".png"}


def sincronizar_portadas(juegos: list[Juego], biblioteca: Path, destino: Path) -> list[str]:
    avisos: list[str] = []
    destino.mkdir(parents=True, exist_ok=True)
    esperadas: set[str] = set()
    usadas: set[Path] = set()
    for juego in juegos:
        portada = _portadas_de(biblioteca / "portadas" / juego.consola.id).get(juego.archivo.stem)
        if portada is None:
            avisos.append(f"Juego sin portada: juegos/{juego.consola.id}/{juego.archivo.name}")
            continue
        usadas.add(portada)
        nombre = nombre_miniatura(juego.etiqueta) + ".png"
        esperadas.add(nombre)
        shutil.copyfile(portada, destino / nombre)
    for vieja in destino.iterdir():
        if vieja.name not in esperadas:
            vieja.unlink()
    raiz_portadas = biblioteca / "portadas"
    if raiz_portadas.is_dir():
        for carpeta in sorted(p for p in raiz_portadas.iterdir() if p.is_dir()):
            for archivo in sorted(p for p in carpeta.iterdir() if p.is_file()):
                if archivo.suffix.lower() != ".png":
                    avisos.append(f"Portada que no es PNG, se ignora: portadas/{carpeta.name}/{archivo.name}")
                elif archivo not in usadas:
                    avisos.append(f"Portada sin juego: portadas/{carpeta.name}/{archivo.name}")
    return avisos


def generar(biblioteca: Path, consolas_json: Path, contrasena: str, base_cfg: Path) -> tuple[int, list[str]]:
    biblioteca = Path(biblioteca)
    core_dir, nombres_utf8, consolas = cargar_consolas(consolas_json)
    preparar_biblioteca(biblioteca, consolas)
    destino = ruta_generado(biblioteca)
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)

    juegos, avisos = escanear_juegos(biblioteca, consolas)
    juegos = nombres_unicos(juegos)
    escribir_json(armar_playlist(juegos, biblioteca, core_dir), destino / "playlists" / ARCHIVO_LISTA)
    avisos += sincronizar_portadas(juegos, biblioteca, destino / "thumbnails" / NOMBRE_LISTA / "Named_Boxarts")
    texto = Path(base_cfg).read_text(encoding="utf-8").replace("{contrasena}", contrasena)
    with open(destino / "gamestick.cfg", "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)
    if not nombres_utf8:
        avisos += [f"Nombre con caracteres especiales, puede no abrir en el stick: "
                   f"{j.archivo.relative_to(biblioteca).as_posix()}" for j in juegos if not j.archivo.name.isascii()]
    return len(juegos), avisos


def elegir_disco(discos: list[dict]) -> int | None:
    candidatos = [d for d in discos
                  if str(d.get("BusType")) == "USB"
                  and DISCO_MIN <= int(d.get("Size") or 0) <= DISCO_MAX
                  and not d.get("IsBoot") and not d.get("IsSystem")]
    return int(candidatos[0]["Number"]) if len(candidatos) == 1 else None


def _leer_ajustes(ruta: Path) -> dict | None:
    if not ruta.exists():
        shutil.copyfile(AQUI / "ajustes.example.json", ruta)
        print(f"Creé {ruta}. Abrilo, poné tu contraseña del menú en \"contrasena_menu\" y volvé a correr esto.")
        return None
    ajustes = json.loads(ruta.read_text(encoding="utf-8-sig"))
    contrasena = str(ajustes.get("contrasena_menu") or "")
    if contrasena in ("", CONTRASENA_EJEMPLO) or any(c in contrasena for c in '"\r\n'):
        print(f"Poné una contraseña propia (sin comillas) en \"contrasena_menu\" de {ruta}.")
        return None
    if not ajustes.get("biblioteca"):
        print(f"Falta \"biblioteca\" en {ruta}.")
        return None
    return ajustes


def _cmd_generar(args: argparse.Namespace) -> int:
    ajustes = _leer_ajustes(args.ajustes)
    if ajustes is None:
        return 1
    biblioteca = Path(ajustes["biblioteca"])
    cantidad, avisos = generar(biblioteca, args.consolas, ajustes["contrasena_menu"], AQUI / "retroarch-base.cfg")
    print(f"Biblioteca: {biblioteca}")
    print(f"{cantidad} juegos en \"{NOMBRE_LISTA}\".")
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
