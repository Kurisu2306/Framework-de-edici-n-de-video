"""Inventario del material bruto de una pieza y estado de la pieza."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path

from .config import Config
from .ffmpeg import ErrorFFmpeg, sondear
from .rutas import Pieza

EXT_VIDEO = (".mp4", ".mov", ".m4v", ".mkv", ".mts", ".avi")
EXT_AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac")
MARCA_APROBADO = ".aprobado"  # en entregables/: la pieza se cerró con «cerrar --ok»
# Funciones de transferencia HDR: HLG (iPhone, la mayoría de móviles) y PQ (HDR10/Dolby).
TRANSFERENCIAS_HDR = ("arib-std-b67", "smpte2084")


@dataclass
class Camara:
    ruta: Path
    ancho: int
    alto: int
    fps: float
    duracion: float
    vfr: bool
    orientacion: str
    normalizado: Path | None = None
    proxy: Path | None = None
    hdr: bool = False


@dataclass
class Clip:
    id: str
    escena: str
    toma: str
    camaras: dict[str, Camara]
    desfases: dict[str, float]
    referencia: str


@dataclass
class Inventario:
    clips: list[Clip] = field(default_factory=list)
    locuciones: list[Path] = field(default_factory=list)
    musica: list[Path] = field(default_factory=list)
    sin_clasificar: list[Path] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def guardar(self, ruta: Path) -> None:
        def conv(o):
            if isinstance(o, Path):
                return str(o)
            raise TypeError(type(o))
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(asdict(self), default=conv, ensure_ascii=False,
                                   indent=2), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "Inventario":
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
        p = lambda v: Path(v) if v is not None else None  # noqa: E731
        clips = []
        for c in d["clips"]:
            cams = {}
            for k, v in c["camaras"].items():
                v = dict(v)
                v["ruta"] = Path(v["ruta"])
                v["normalizado"] = p(v.get("normalizado"))
                v["proxy"] = p(v.get("proxy"))
                cams[k] = Camara(**v)
            clips.append(Clip(id=c["id"], escena=c["escena"], toma=c["toma"],
                              camaras=cams, desfases=dict(c["desfases"]),
                              referencia=c["referencia"]))
        return cls(clips=clips,
                   locuciones=[Path(x) for x in d["locuciones"]],
                   musica=[Path(x) for x in d["musica"]],
                   sin_clasificar=[Path(x) for x in d["sin_clasificar"]],
                   avisos=list(d["avisos"]))


def parsear_nombre(nombre: str, patrones: list[str]) -> tuple[str, str] | None:
    """(escena, toma) sin ceros a la izquierda, o None si no coincide ningún patrón."""
    for patron in patrones:
        m = re.search(patron, nombre)
        if m:
            return str(int(m.group("escena"))), str(int(m.group("toma")))
    return None


def _fraccion(txt: str | None) -> float:
    try:
        f = Fraction(txt or "0/1")
        return float(f)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _rotacion(stream: dict) -> int:
    rot = 0
    for sd in stream.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(round(float(sd["rotation"])))
    if not rot:
        try:
            rot = int(float((stream.get("tags") or {}).get("rotate", 0)))
        except ValueError:
            rot = 0
    return rot


def _leer_camara(ruta: Path) -> Camara:
    info = sondear(ruta)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if v is None:
        raise ErrorFFmpeg(f"{ruta} no tiene pista de video.")
    ancho, alto = int(v["width"]), int(v["height"])
    if abs(_rotacion(v)) % 180 == 90:
        ancho, alto = alto, ancho
    r, avg = _fraccion(v.get("r_frame_rate")), _fraccion(v.get("avg_frame_rate"))
    fps = avg or r
    vfr = bool(r and avg and abs(r - avg) / max(r, avg) > 0.01)
    try:
        dur = float(v.get("duration") or info.get("format", {}).get("duration") or 0)
    except ValueError:
        dur = 0.0
    hdr = str(v.get("color_transfer") or "").lower() in TRANSFERENCIAS_HDR
    return Camara(ruta=ruta, ancho=ancho, alto=alto, fps=fps, duracion=dur, vfr=vfr,
                  orientacion="vertical" if alto > ancho else "horizontal", hdr=hdr)


def _archivos(carpeta: Path, exts: tuple[str, ...]) -> list[Path]:
    if not carpeta.is_dir():
        return []
    return sorted(p for p in carpeta.rglob("*")
                  if p.is_file() and not p.name.startswith(".")
                  and p.suffix.lower() in exts)


def _num(s: str) -> int:
    return int(s)


def crear_inventario(pieza: Pieza, cfg: Config) -> Inventario:
    inv = Inventario()
    inv.locuciones = _archivos(pieza.locucion, EXT_AUDIO)
    inv.musica = _archivos(pieza.musica, EXT_AUDIO)

    todos = _archivos(pieza.bruto, EXT_VIDEO + EXT_AUDIO)
    # (escena, toma) -> orientacion -> [Camara]
    grupos: dict[tuple[str, str], dict[str, list[Camara]]] = {}
    for ruta in todos:
        if ruta.suffix.lower() in EXT_AUDIO:
            inv.sin_clasificar.append(ruta)
            inv.avisos.append(
                f"{ruta.name}: es un archivo de audio en bruto/; pon las locuciones "
                f"en locucion/. Queda sin clasificar.")
            continue
        et = parsear_nombre(ruta.name, cfg.patrones_nombre)
        if et is None:
            inv.sin_clasificar.append(ruta)
            inv.avisos.append(
                f"{ruta.name}: no se reconoce escena/toma en el nombre. "
                f"Queda sin clasificar (renómbralo, p. ej. E01_T01_H.mp4).")
            continue
        try:
            cam = _leer_camara(ruta)
        except ErrorFFmpeg as e:
            inv.sin_clasificar.append(ruta)
            inv.avisos.append(f"{ruta.name}: no se pudo leer ({e}). Queda sin clasificar.")
            continue
        grupos.setdefault(et, {}).setdefault(cam.orientacion, []).append(cam)

    for (escena, toma), por_orient in sorted(
            grupos.items(), key=lambda kv: (_num(kv[0][0]), _num(kv[0][1]))):
        camaras: dict[str, Camara] = {}
        for orient, lista in por_orient.items():
            elegida = max(lista, key=lambda c: c.duracion)
            if len(lista) > 1:
                nombres = ", ".join(c.ruta.name for c in lista)
                inv.avisos.append(
                    f"Escena {escena} toma {toma} ({orient}): hay varios archivos "
                    f"({nombres}). Se usa el más largo: {elegida.ruta.name}.")
            camaras[orient] = elegida
        referencia = "horizontal" if "horizontal" in camaras else "vertical"
        inv.clips.append(Clip(
            id=f"E{int(escena):02d}_T{int(toma):02d}", escena=escena, toma=toma, camaras=camaras,
            desfases={k: 0.0 for k in camaras}, referencia=referencia))
    return inv


def estado_pieza(pieza: Pieza) -> str:
    if not _archivos(pieza.bruto, EXT_VIDEO):
        return "sin_material"
    if pieza.guion() is None:
        return "sin_guion"
    if pieza.revisar.is_dir():
        return "revisar"
    if pieza.entregables.is_dir() and any(
            p.is_file() and p.suffix.lower() == ".mp4"
            for p in pieza.entregables.iterdir()):
        # Solo «cerrar --ok» (tras una revisión aprobada) deja la marca .aprobado.
        if (pieza.entregables / MARCA_APROBADO).is_file():
            return "hecha"
        return "en_curso"
    return "pendiente"
