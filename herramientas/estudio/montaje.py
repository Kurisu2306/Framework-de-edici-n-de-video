"""Montaje: esquema de _trabajo/montaje.json, validación y ajuste a palabras."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from .ffmpeg import ErrorFFmpeg, sondear
from .inventario import Inventario
from .rutas import Pieza, ruta_escribible

TOL = 1e-6


class MontajeInvalido(Exception):
    """montaje.json no existe, está mal formado o no cumple el esquema."""


@dataclass
class Corte:
    clip: str
    entrada: float
    salida: float
    audio: bool = True
    motivo: str = ""


@dataclass
class TramoLocucion:
    archivo: str
    entrada: float
    salida: float
    en: float


@dataclass
class Musica:
    archivo: str
    volumen_db: float = -20.0


@dataclass
class VersionMontaje:
    cortes: list[Corte] = field(default_factory=list)
    locucion: list[TramoLocucion] = field(default_factory=list)
    musica: Musica | None = None


@dataclass
class Montaje:
    versiones: dict[str, VersionMontaje] = field(default_factory=dict)
    version: int = 1


def duracion(version: VersionMontaje) -> float:
    return sum(c.salida - c.entrada for c in version.cortes)


def limite_version(nombre: str) -> float | None:
    if nombre == "completa":
        return 60.0
    m = re.fullmatch(r"(\d+)s", nombre)
    return float(m.group(1)) if m else None


# ---------------------------------------------------------------- carga / guardado

def _num(v, donde: str, campo: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise MontajeInvalido(f"{donde}: «{campo}» debe ser un número (es {v!r}).")
    return float(v)


def _bool(v, donde: str, campo: str) -> bool:
    if not isinstance(v, bool):
        raise MontajeInvalido(f"{donde}: «{campo}» debe ser true o false (sin comillas), "
                              f"no {v!r}.")
    return v


def _montaje_desde_dict(d) -> Montaje:
    if not isinstance(d, dict) or not isinstance(d.get("versiones"), dict) or not d["versiones"]:
        raise MontajeInvalido('montaje.json debe tener un objeto "versiones" con al menos una versión.')
    versiones: dict[str, VersionMontaje] = {}
    for nombre, v in d["versiones"].items():
        if not isinstance(v, dict) or not isinstance(v.get("cortes"), list):
            raise MontajeInvalido(f'Versión "{nombre}": falta la lista "cortes".')
        cortes = []
        for i, c in enumerate(v["cortes"], 1):
            donde = f'Versión "{nombre}", corte {i}'
            if not isinstance(c, dict) or not isinstance(c.get("clip"), str):
                raise MontajeInvalido(f'{donde}: falta "clip".')
            if "entrada" not in c or "salida" not in c:
                raise MontajeInvalido(f'{donde}: faltan "entrada" y/o "salida".')
            cortes.append(Corte(c["clip"], _num(c["entrada"], donde, "entrada"),
                                _num(c["salida"], donde, "salida"),
                                _bool(c.get("audio", True), donde, "audio"),
                                str(c.get("motivo", ""))))
        tramos = v.get("locucion")
        if tramos is None:
            tramos = []
        if not isinstance(tramos, list):
            raise MontajeInvalido(f'Versión "{nombre}": «locucion» debe ser una lista '
                                  f'de tramos ([...]), aunque solo haya uno.')
        locucion = []
        for i, t in enumerate(tramos, 1):
            donde = f'Versión "{nombre}", locución {i}'
            if not isinstance(t, dict) or not isinstance(t.get("archivo"), str):
                raise MontajeInvalido(f'{donde}: falta "archivo".')
            for k in ("entrada", "salida", "en"):
                if k not in t:
                    raise MontajeInvalido(f'{donde}: falta "{k}".')
            locucion.append(TramoLocucion(t["archivo"], _num(t["entrada"], donde, "entrada"),
                                          _num(t["salida"], donde, "salida"),
                                          _num(t["en"], donde, "en")))
        mus = v.get("musica")
        musica = None
        if mus is not None:
            donde = f'Versión "{nombre}", musica'
            if not isinstance(mus, dict) or not isinstance(mus.get("archivo"), str):
                raise MontajeInvalido(f'{donde}: falta "archivo".')
            musica = Musica(mus["archivo"], _num(mus.get("volumen_db", -20), donde, "volumen_db"))
        versiones[nombre] = VersionMontaje(cortes, locucion, musica)
    version = d.get("version", 1)
    if isinstance(version, bool) or not isinstance(version, (int, float)):
        raise MontajeInvalido(f"montaje.json: «version» debe ser un número (es {version!r}).")
    return Montaje(versiones=versiones, version=int(version))


def ruta_montaje(pieza: Pieza) -> Path:
    return pieza.trabajo / "montaje.json"


def cargar_montaje(pieza: Pieza) -> Montaje:
    ruta = ruta_montaje(pieza)
    if not ruta.exists():
        raise MontajeInvalido(f"No existe montaje.json en {ruta}. Escríbelo en _trabajo/ antes de validar.")
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise MontajeInvalido(f"montaje.json mal formado: error en la línea {e.lineno}, "
                              f"columna {e.colno} ({e.msg}).") from e
    return _montaje_desde_dict(d)


def montaje_a_dict(m: Montaje) -> dict:
    out = {}
    for nombre, v in m.versiones.items():
        out[nombre] = {
            "cortes": [{"clip": c.clip, "entrada": c.entrada, "salida": c.salida,
                        "audio": c.audio, "motivo": c.motivo} for c in v.cortes],
            "locucion": [{"archivo": t.archivo, "entrada": t.entrada, "salida": t.salida,
                          "en": t.en} for t in v.locucion],
            "musica": None if v.musica is None else
            {"archivo": v.musica.archivo, "volumen_db": v.musica.volumen_db},
        }
    return {"version": m.version, "versiones": out}


def guardar_montaje(pieza: Pieza, m: Montaje) -> Path:
    destino = ruta_escribible(pieza, ruta_montaje(pieza))
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(montaje_a_dict(m), ensure_ascii=False, indent=2),
                       encoding="utf-8")
    return destino


# ---------------------------------------------------------------- validación

def _dur_ref(clip) -> float:
    return clip.camaras[clip.referencia].duracion


def _chequear_rango(ent: float, sal: float, dur: float, donde: str, fuente: str) -> list[str]:
    errs = []
    if ent < -TOL:
        errs.append(f"{donde}: la entrada ({ent:.2f} s) es negativa.")
    if ent >= sal - TOL:
        errs.append(f"{donde}: la entrada ({ent:.2f} s) debe ser menor que la salida ({sal:.2f} s).")
    if sal > dur + TOL:
        errs.append(f"{donde}: la salida ({sal:.2f} s) supera la duración de {fuente} ({dur:.2f} s).")
    return errs


def validar(pieza: Pieza, montaje: Montaje, inv: Inventario,
            analisis: dict[str, dict], duracion_cortinilla: float) -> list[str]:
    """Devuelve lista de errores en español; vacía = montaje válido."""
    errs: list[str] = []
    clips = {c.id: c for c in inv.clips}
    for nombre, v in montaje.versiones.items():
        pref = f'Versión "{nombre}"'
        if not v.cortes:
            errs.append(f"{pref}: la lista de cortes está vacía.")
        for i, c in enumerate(v.cortes, 1):
            donde = f"{pref}, corte {i} ({c.clip})"
            clip = clips.get(c.clip)
            if clip is None:
                errs.append(f"{donde}: el clip {c.clip} no existe en el inventario.")
                continue
            errs += _chequear_rango(c.entrada, c.salida, _dur_ref(clip), donde, f"el clip {c.clip}")
            for orient, cam in clip.camaras.items():
                if orient == clip.referencia:
                    continue
                d = clip.desfases.get(orient, 0.0)
                if c.entrada + d < -TOL or c.salida + d > cam.duracion + TOL:
                    errs.append(f"{donde}: el tramo [{c.entrada + d:.2f}, {c.salida + d:.2f}] s "
                                f"queda fuera de la cámara {orient} del clip {c.clip} "
                                f"(dura {cam.duracion:.2f} s).")
        total = duracion(v)
        lim = limite_version(nombre)
        if lim is None:
            errs.append(f'{pref}: versión desconocida (usa "completa", "30s" o un nombre como "15s").')
        elif total + duracion_cortinilla > lim + TOL:
            errs.append(f"{pref}: dura {total + duracion_cortinilla:.2f} s "
                        f"({total:.2f} s de cortes + {duracion_cortinilla:.2f} s de cortinilla) "
                        f"y el límite es {lim:g} s.")
        for i, t in enumerate(v.locucion, 1):
            donde = f"{pref}, locución {i} ({t.archivo})"
            dur_src = None
            if t.archivo.startswith("clip:"):
                cid = t.archivo[5:]
                if cid not in clips:
                    errs.append(f"{donde}: el clip {cid} no existe en el inventario.")
                else:
                    dur_src, fuente = _dur_ref(clips[cid]), f"el clip {cid}"
            else:
                ruta = pieza.raiz / t.archivo
                if not ruta.is_file():
                    errs.append(f"{donde}: no existe el archivo {t.archivo}.")
                else:
                    try:
                        dur_src = float(sondear(ruta)["format"]["duration"])
                        fuente = f"el archivo {t.archivo}"
                    except (ErrorFFmpeg, KeyError, ValueError) as e:
                        errs.append(f"{donde}: no se pudo leer la duración ({e}).")
            if dur_src is not None:
                errs += _chequear_rango(t.entrada, t.salida, dur_src, donde, fuente)
            if t.en < -TOL:
                errs.append(f"{donde}: «en» ({t.en:.2f} s) es negativo.")
            if t.en + (t.salida - t.entrada) > total + TOL:
                errs.append(f"{donde}: termina en {t.en + t.salida - t.entrada:.2f} s, "
                            f"fuera de la línea de tiempo de la versión ({total:.2f} s).")
        if v.musica is not None and not (pieza.raiz / v.musica.archivo).is_file():
            errs.append(f"{pref}: no existe el archivo de música {v.musica.archivo}.")
    return errs


# ---------------------------------------------------------------- ajuste a palabras

def _clave_analisis(archivo: str) -> str:
    return archivo[5:] if archivo.startswith("clip:") else archivo


def _ajustar(entrada: float, salida: float, an: dict | None, margen: float) -> tuple[float, float]:
    if not an:
        return entrada, salida
    nueva_e, nueva_s = entrada, salida
    palabras = sorted(an.get("palabras", []), key=lambda p: (p["inicio"], p["fin"]))
    for i, p in enumerate(palabras):
        # El margen nunca invade la palabra vecina: así el ajuste es un punto fijo
        # (validar dos veces no reescribe montaje.json ni regenera subtítulos).
        if p["inicio"] < entrada < p["fin"]:
            nueva_e = p["inicio"] - margen
            if i > 0:
                nueva_e = max(nueva_e, palabras[i - 1]["fin"])
        if p["inicio"] < salida < p["fin"]:
            nueva_s = p["fin"] + margen
            if i + 1 < len(palabras):
                nueva_s = min(nueva_s, palabras[i + 1]["inicio"])
    dur = an.get("duracion")
    nueva_e = max(0.0, nueva_e)
    nueva_s = max(0.0, nueva_s)
    if dur is not None:
        nueva_e, nueva_s = min(nueva_e, dur), min(nueva_s, dur)
    return round(nueva_e, 6), round(nueva_s, 6)


def ajustar_a_palabras(montaje: Montaje, analisis: dict[str, dict],
                       margen: float = 0.08) -> Montaje:
    """Devuelve un montaje nuevo con los bordes movidos fuera de las palabras."""
    nuevas = {}
    for nombre, v in montaje.versiones.items():
        cortes = []
        for c in v.cortes:
            if c.audio:
                e, s = _ajustar(c.entrada, c.salida, analisis.get(c.clip), margen)
                c = replace(c, entrada=e, salida=s)
            else:
                c = replace(c)
            cortes.append(c)
        tramos = []
        for t in v.locucion:
            e, s = _ajustar(t.entrada, t.salida, analisis.get(_clave_analisis(t.archivo)), margen)
            tramos.append(replace(t, entrada=e, salida=s))
        nuevas[nombre] = VersionMontaje(cortes, tramos,
                                        replace(v.musica) if v.musica else None)
    return Montaje(versiones=nuevas, version=montaje.version)
