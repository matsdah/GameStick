"""Actualiza la SD del GameStick: arma la lista "Mis juegos" de RetroArch,
copia las portadas y escribe la configuración, a partir de las carpetas
juegos/ y portadas/ de la SD."""
from __future__ import annotations

import argparse
import json
import shutil
import string
import sys
from dataclasses import dataclass
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ETIQUETA_SD = "GAMESTICK"
CONTRASENA_EJEMPLO = "cambiame"
CARPETAS_FIJAS = ["juegos", "portadas", "bios", "config", "config/juegos", "partidas", ".sistema"]
RUTA_LISTA = Path(".sistema/playlists/Mis juegos.lpl")
RUTA_MINIATURAS = Path(".sistema/thumbnails/Mis juegos/Named_Boxarts")
RUTA_CFG = Path(".sistema/gamestick.cfg")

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
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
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
        for archivo in sorted(p for p in carpeta.iterdir() if p.is_file()):
            if archivo.suffix.lower() in consola.extensiones:
                juegos.append(Juego(consola=consola, archivo=archivo, etiqueta=archivo.stem))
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


def armar_playlist(juegos: list[Juego], sd: Path, core_dir: str, montaje: str = "/mnt/extended") -> dict:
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


def _etiqueta_volumen(raiz: str) -> str | None:
    import ctypes

    nombre = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(raiz), nombre, 261, None, None, None, None, 0)
    return nombre.value if ok else None


def buscar_sd(forzada: str | None = None) -> Path | None:
    if forzada:
        raiz = forzada.rstrip("\\/:") + ":\\"
        return Path(raiz) if _etiqueta_volumen(raiz) == ETIQUETA_SD else None
    encontradas = [f"{letra}:\\" for letra in string.ascii_uppercase
                   if Path(f"{letra}:\\").exists() and _etiqueta_volumen(f"{letra}:\\") == ETIQUETA_SD]
    return Path(encontradas[0]) if len(encontradas) == 1 else None


def preparar_sd(sd: Path, consolas: dict[str, Consola]) -> None:
    for carpeta in CARPETAS_FIJAS:
        (sd / carpeta).mkdir(parents=True, exist_ok=True)
    for cid in consolas:
        (sd / "juegos" / cid).mkdir(exist_ok=True)
        (sd / "portadas" / cid).mkdir(exist_ok=True)
    leeme = sd / "LEEME.txt"
    if not leeme.exists():
        shutil.copyfile(AQUI / "LEEME.txt", leeme)


def _portadas_de(carpeta: Path) -> dict[str, Path]:
    if not carpeta.is_dir():
        return {}
    return {p.stem: p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() == ".png"}


def sincronizar_portadas(juegos: list[Juego], sd: Path) -> list[str]:
    avisos: list[str] = []
    destino = sd / RUTA_MINIATURAS
    destino.mkdir(parents=True, exist_ok=True)
    esperadas: set[str] = set()
    usadas: set[Path] = set()
    for juego in juegos:
        portada = _portadas_de(sd / "portadas" / juego.consola.id).get(juego.archivo.stem)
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
    raiz_portadas = sd / "portadas"
    if raiz_portadas.is_dir():
        for carpeta in sorted(p for p in raiz_portadas.iterdir() if p.is_dir()):
            for archivo in sorted(p for p in carpeta.iterdir() if p.is_file()):
                if archivo.suffix.lower() != ".png":
                    avisos.append(f"Portada que no es PNG, se ignora: portadas/{carpeta.name}/{archivo.name}")
                elif archivo not in usadas:
                    avisos.append(f"Portada sin juego: portadas/{carpeta.name}/{archivo.name}")
    return avisos


def escribir_cfg(sd: Path, contrasena: str, base: Path) -> None:
    texto = Path(base).read_text(encoding="utf-8").replace("{contrasena}", contrasena)
    ruta = sd / RUTA_CFG
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


def _leer_ajustes(ruta: Path) -> dict | None:
    if not ruta.exists():
        shutil.copyfile(AQUI / "ajustes.example.json", ruta)
        print(f"Creé {ruta}. Abrilo, poné tu contraseña del menú en \"contrasena_menu\" y volvé a correr esto.")
        return None
    ajustes = json.loads(ruta.read_text(encoding="utf-8"))
    contrasena = str(ajustes.get("contrasena_menu") or "")
    if contrasena in ("", CONTRASENA_EJEMPLO) or any(c in contrasena for c in '"\r\n'):
        print(f"Poné una contraseña propia (sin comillas) en \"contrasena_menu\" de {ruta}.")
        return None
    return ajustes


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Actualiza la SD GAMESTICK.")
    parser.add_argument("--sd", help="Letra de la unidad de la SD, por ejemplo E:")
    parser.add_argument("--ajustes", type=Path, default=AQUI / "ajustes.local.json")
    parser.add_argument("--consolas", type=Path, default=AQUI / "consolas.json")
    args = parser.parse_args(argv)

    ajustes = _leer_ajustes(args.ajustes)
    if ajustes is None:
        return 1
    core_dir, nombres_utf8, consolas = cargar_consolas(args.consolas)

    sd = buscar_sd(args.sd or ajustes.get("sd"))
    if sd is None:
        print(f"No encontré la SD {ETIQUETA_SD}. Poné la SD en la PC (o indicá la letra con --sd E:).")
        return 2

    preparar_sd(sd, consolas)
    juegos, avisos = escanear_juegos(sd, consolas)
    juegos = nombres_unicos(juegos)
    escribir_json(armar_playlist(juegos, sd, core_dir), sd / RUTA_LISTA)
    avisos += sincronizar_portadas(juegos, sd)
    escribir_cfg(sd, ajustes["contrasena_menu"], AQUI / "retroarch-base.cfg")
    if not nombres_utf8:
        avisos += [f"Nombre con acentos u otros caracteres especiales, puede no abrir en el stick: "
                   f"{j.archivo.relative_to(sd).as_posix()}" for j in juegos if not j.archivo.name.isascii()]

    print(f"Listo: {len(juegos)} juegos en \"{NOMBRE_LISTA}\" ({sd}).")
    for aviso in avisos:
        print(f"  Aviso: {aviso}")
    print("Expulsá la SD desde Windows antes de sacarla.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
