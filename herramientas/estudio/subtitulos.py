"""Subtítulos palabra a palabra: timeline, agrupado, ASS (quemado) y SRT."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .analisis import Palabra
from .config import Marca
from .montaje import VersionMontaje
from .rutas import Pieza, ruta_escribible

RESOLUCIONES = {"9x16": (1080, 1920), "4x5": (1080, 1350), "16x9": (1920, 1080)}
COLA_ULTIMA_PALABRA = 0.25
MAX_CARACTERES_SRT = 42
PAUSA_SRT = 0.6


# ---------------------------------------------------------------- timeline

def _palabras_de(analisis: dict[str, dict], clave: str) -> list[dict]:
    if clave not in analisis:
        raise KeyError(f"Falta el análisis de '{clave}'. Ejecuta el análisis de la pieza "
                       f"antes de generar subtítulos.")
    return analisis[clave].get("palabras", [])


def _tramo(palabras: list[dict], entrada: float, salida: float, destino: float) -> list[Palabra]:
    """Palabras cuyo punto medio cae en [entrada, salida], recortadas y desplazadas."""
    res = []
    for w in palabras:
        ini, fin = float(w["inicio"]), float(w["fin"])
        medio = (ini + fin) / 2
        if not (entrada <= medio <= salida):
            continue
        ini, fin = max(ini, entrada), min(fin, salida)
        res.append(Palabra(str(w["texto"]), destino + (ini - entrada),
                           destino + (fin - entrada), float(w.get("prob", 1.0))))
    return res


def palabras_timeline(version: VersionMontaje, analisis: dict[str, dict]) -> list[Palabra]:
    res: list[Palabra] = []
    t = 0.0
    for c in version.cortes:
        if c.audio:
            res += _tramo(_palabras_de(analisis, c.clip), c.entrada, c.salida, t)
        t += c.salida - c.entrada
    for tr in version.locucion:
        clave = tr.archivo[5:] if tr.archivo.startswith("clip:") else tr.archivo
        res += _tramo(_palabras_de(analisis, clave), tr.entrada, tr.salida, tr.en)
    return sorted(res, key=lambda p: (p.inicio, p.fin))


# ---------------------------------------------------------------- JSON editable

def ruta_subtitulos(pieza: Pieza, nombre_version: str) -> Path:
    return pieza.trabajo / f"subtitulos_{nombre_version}.json"


def generar_subtitulos(pieza: Pieza, nombre_version: str, version: VersionMontaje,
                       analisis: dict[str, dict]) -> Path:
    ruta = ruta_subtitulos(pieza, nombre_version)
    montaje = pieza.trabajo / "montaje.json"
    if ruta.exists() and (not montaje.exists()
                          or ruta.stat().st_mtime > montaje.stat().st_mtime):
        return ruta  # puede tener correcciones manuales
    datos = [{"texto": p.texto, "inicio": round(p.inicio, 3), "fin": round(p.fin, 3)}
             for p in palabras_timeline(version, analisis)]
    destino = ruta_escribible(pieza, ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return destino


def cargar_subtitulos(ruta: Path) -> list[Palabra]:
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return [Palabra(str(d["texto"]), float(d["inicio"]), float(d["fin"]), 1.0) for d in datos]


# ---------------------------------------------------------------- agrupado

def agrupar(palabras: list[Palabra], max_palabras: int = 3, max_caracteres: int = 18,
            pausa_corte: float = 0.35) -> list[list[Palabra]]:
    grupos: list[list[Palabra]] = []
    actual: list[Palabra] = []
    for p in palabras:
        if actual:
            largo = len(" ".join(w.texto for w in actual + [p]))
            if (len(actual) >= max_palabras or largo > max_caracteres
                    or p.inicio - actual[-1].fin > pausa_corte):
                grupos.append(actual)
                actual = []
        actual.append(p)
    if actual:
        grupos.append(actual)
    return grupos


# ---------------------------------------------------------------- ASS

def color_ass(color: str) -> str:
    m = re.fullmatch(r"#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})", str(color).strip())
    if not m:
        raise ValueError(f"Color inválido '{color}': usa el formato #RRGGBB (p. ej. #FFD400).")
    r, g, b = (x.upper() for x in m.groups())
    return f"&H00{b}{g}{r}"


def _escapar(texto: str, mayusculas: bool = True) -> str:
    t = " ".join(texto.split())
    if mayusculas:
        t = t.upper()
    return t.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _t_ass(s: float) -> str:
    cs = max(0, round(s * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s_, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s_:02d}.{cs:02d}"


def escribir_ass(grupos: list[list[Palabra]], formato: str, marca: Marca, destino: Path) -> None:
    if formato not in RESOLUCIONES:
        raise ValueError(f"Formato desconocido '{formato}'. Usa: {', '.join(RESOLUCIONES)}.")
    ancho, alto = RESOLUCIONES[formato]
    tam = round(marca.tamano_relativo * ancho)
    margen_v = round(marca.zonas_seguras[formato]["abajo"] * alto)
    c_texto, c_res, c_borde = (color_ass(marca.color_texto), color_ass(marca.color_resaltado),
                               color_ass(marca.color_borde))
    lineas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ancho}", f"PlayResY: {alto}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Estudio,{marca.fuente_nombre},{tam},{c_texto},{c_texto},{c_borde},"
        f"&H00000000,-1,0,0,0,100,100,0,0,1,4,0,2,40,40,{margen_v},1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for gi, grupo in enumerate(grupos):
        if not grupo:
            continue
        sig_grupo = next((g[0].inicio for g in grupos[gi + 1:] if g), None)
        for i, p in enumerate(grupo):
            if i + 1 < len(grupo):
                fin = grupo[i + 1].inicio
            else:
                fin = p.fin + COLA_ULTIMA_PALABRA
                if sig_grupo is not None:
                    fin = min(fin, sig_grupo)
            fin = max(fin, p.inicio)
            partes = []
            for j, w in enumerate(grupo):
                txt = _escapar(w.texto, marca.mayusculas)
                partes.append(f"{{\\c{c_res}&}}{txt}{{\\c{c_texto}&}}" if j == i else txt)
            lineas.append(f"Dialogue: 0,{_t_ass(p.inicio)},{_t_ass(fin)},Estudio,,0,0,0,,"
                          f"{{\\an2}}{' '.join(partes)}")
    Path(destino).write_text("\n".join(lineas) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- SRT

def _t_srt(s: float) -> str:
    ms = max(0, round(s * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s_, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s_:02d},{ms:03d}"


def escribir_srt(palabras: list[Palabra], destino: Path) -> None:
    frases: list[list[Palabra]] = []
    for p in palabras:
        if frases:
            ult = frases[-1]
            if (len(" ".join(w.texto for w in ult + [p])) <= MAX_CARACTERES_SRT
                    and p.inicio - ult[-1].fin <= PAUSA_SRT):
                ult.append(p)
                continue
        frases.append([p])
    bloques = [f"{i}\n{_t_srt(f[0].inicio)} --> {_t_srt(f[-1].fin)}\n"
               f"{' '.join(w.texto for w in f)}\n\n" for i, f in enumerate(frases, 1)]
    Path(destino).write_text("".join(bloques), encoding="utf-8")
