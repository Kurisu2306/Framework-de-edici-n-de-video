"""Configuración global (config.json) y de marca (Marca/marca.json)."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

PATRONES_NOMBRE = [
    r"(?i)(?:^|[^a-z])(?:e|esc|escena|s|sc)[ _-]?(?P<escena>\d+)[^0-9]*?(?:t|tk|toma|take)[ _-]?(?P<toma>\d+)",
    r"(?P<escena>\d+)[ _.-](?P<toma>\d+)",
]

ZONAS_SEGURAS = {
    "9x16": {"abajo": 0.25, "arriba": 0.10},
    "4x5": {"abajo": 0.15, "arriba": 0.08},
    "16x9": {"abajo": 0.10, "arriba": 0.06},
}


@dataclass
class Config:
    proyectos: Path
    formatos: list[str] = field(default_factory=lambda: ["9x16", "4x5", "16x9"])
    versiones: list[str] = field(default_factory=lambda: ["completa", "30s"])
    whisper_modelo: str = "small"
    whisper_dispositivo: str = "cpu"
    patrones_nombre: list[str] = field(default_factory=lambda: list(PATRONES_NOMBRE))


def _leer_json(ruta: Path, que: str) -> dict:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{que} ({ruta}) no es un JSON válido: {e}") from e
    if not isinstance(datos, dict):
        raise ValueError(f"{que} ({ruta}) debe ser un objeto JSON.")
    return datos


def cargar_config(raiz_repo: Path) -> Config:
    raiz_repo = Path(raiz_repo)
    cfg = Config(proyectos=raiz_repo / "Proyectos")
    ruta = raiz_repo / "config.json"
    if not ruta.exists():
        return cfg
    d = _leer_json(ruta, "config.json")
    if "proyectos" in d:
        p = Path(d["proyectos"])
        cfg.proyectos = p if p.is_absolute() else raiz_repo / p
    if "formatos" in d:
        cfg.formatos = [str(x) for x in d["formatos"]]
    if "versiones" in d:
        cfg.versiones = [str(x) for x in d["versiones"]]
    w = d.get("whisper", {})
    if "modelo" in w:
        cfg.whisper_modelo = str(w["modelo"])
    if "dispositivo" in w:
        cfg.whisper_dispositivo = str(w["dispositivo"])
    if "patrones_nombre" in d:
        cfg.patrones_nombre = [str(x) for x in d["patrones_nombre"]]
    return cfg


@dataclass
class Marca:
    logo: Path | None = None
    cortinillas: dict[str, Path] = field(default_factory=dict)
    fuente: Path | None = None
    fuente_nombre: str = "DejaVu Sans"
    color_texto: str = "#FFFFFF"
    color_resaltado: str = "#FFD400"
    color_borde: str = "#000000"
    tamano_relativo: float = 0.055
    logo_posicion: str = "arriba_derecha"
    logo_ancho_relativo: float = 0.14
    logo_margen_relativo: float = 0.04
    mayusculas: bool = True
    zonas_seguras: dict[str, dict] = field(
        default_factory=lambda: copy.deepcopy(ZONAS_SEGURAS))


def _ruta_marca(dir_marca: Path, valor: str | None, defecto: str) -> Path | None:
    p = dir_marca / (valor or defecto)
    return p if p.exists() else None


def cargar_marca(dir_marca: Path) -> Marca:
    dir_marca = Path(dir_marca)
    d: dict = {}
    ruta = dir_marca / "marca.json"
    if ruta.exists():
        d = _leer_json(ruta, "marca.json")
    m = Marca()
    m.logo = _ruta_marca(dir_marca, d.get("logo"), "logo.png")
    cort = d.get("cortinillas", {}) or {}
    for clave, defecto in (("vertical", "cortinilla_vertical.mp4"),
                           ("horizontal", "cortinilla_horizontal.mp4")):
        p = _ruta_marca(dir_marca, cort.get(clave), defecto)
        if p:
            m.cortinillas[clave] = p
    if d.get("fuente"):
        m.fuente = _ruta_marca(dir_marca, d["fuente"], "")
    else:
        fuentes = dir_marca / "fuentes"
        if fuentes.is_dir():
            ordenadas = sorted(p for p in fuentes.iterdir()
                               if p.suffix.lower() in (".ttf", ".otf"))
            m.fuente = ordenadas[0] if ordenadas else None
    for clave in ("fuente_nombre", "color_texto", "color_resaltado", "color_borde",
                  "logo_posicion"):
        if clave in d:
            setattr(m, clave, str(d[clave]))
    for clave in ("tamano_relativo", "logo_ancho_relativo", "logo_margen_relativo"):
        if clave in d:
            setattr(m, clave, float(d[clave]))
    if "mayusculas" in d:
        if not isinstance(d["mayusculas"], bool):
            raise ValueError(f"marca.json: «mayusculas» debe ser true o false "
                             f"(sin comillas), no {d['mayusculas']!r}.")
        m.mayusculas = d["mayusculas"]
    for fmt, zonas in (d.get("zonas_seguras") or {}).items():
        m.zonas_seguras.setdefault(fmt, {}).update(zonas)
    return m
