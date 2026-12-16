"""Actualiza la SD del GameStick: arma la lista "Mis juegos" de RetroArch,
copia las portadas y escribe la configuración, a partir de las carpetas
juegos/ y portadas/ de la SD."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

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
