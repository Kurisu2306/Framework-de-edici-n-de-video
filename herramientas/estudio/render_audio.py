"""Mezcla de audio del render: clips + locución + música con ducking; loudnorm."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from . import ffmpeg
from .inventario import Inventario
from .montaje import VersionMontaje
from .rutas import Pieza

FORMATO_AUDIO = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
LOUDNORM = "I=-14:TP=-1:LRA=11"


def fuente_locucion(pieza: Pieza, inv: Inventario, archivo: str) -> Path:
    """Archivo de un tramo de locución ("clip:<id>" → normalizado de su cámara de referencia)."""
    if archivo.startswith("clip:"):
        cid = archivo[5:]
        clip = next((c for c in inv.clips if c.id == cid), None)
        if clip is None:
            raise ValueError(f"Locución «{archivo}»: el clip {cid} no existe en el inventario.")
        norm = clip.camaras[clip.referencia].normalizado
        if norm is None or not Path(norm).exists():
            raise ValueError(f"Locución «{archivo}»: el clip {cid} no está normalizado. "
                             f"Ejecuta la normalización antes de renderizar.")
        return Path(norm)
    ruta = pieza.raiz / archivo
    if not ruta.is_file():
        raise ValueError(f"Locución: no existe el archivo {archivo}.")
    return ruta


def mezclar(pieza: Pieza, inv: Inventario, version: VersionMontaje, pista_clips: str,
            duracion: float, salida: str, cwd: Path) -> None:
    """Escribe `salida` (wav, relativo a `cwd`) con clips + locución + música (ducking)."""
    args = ["-i", pista_clips]
    filtros = [f"[0:a]{FORMATO_AUDIO}[c0]"]
    voces = ["[c0]"]
    for i, t in enumerate(version.locucion, 1):
        args += ["-i", fuente_locucion(pieza, inv, t.archivo)]
        ms = max(0, round(t.en * 1000))
        filtros.append(f"[{i}:a]atrim=start={t.entrada:.6f}:end={t.salida:.6f},"
                       f"asetpts=PTS-STARTPTS,{FORMATO_AUDIO},adelay={ms}:all=1[l{i}]")
        voces.append(f"[l{i}]")
    if len(voces) > 1:
        filtros.append(f"{''.join(voces)}amix=inputs={len(voces)}:duration=first:"
                       f"normalize=0[voz]")
    else:
        filtros.append("[c0]anull[voz]")
    if version.musica is not None:
        ruta_m = pieza.raiz / version.musica.archivo
        if not ruta_m.is_file():
            raise ValueError(f"No existe el archivo de música {version.musica.archivo}.")
        n = len(version.locucion) + 1
        args += ["-stream_loop", "-1", "-i", ruta_m]
        filtros += [
            f"[{n}:a]atrim=end={duracion:.6f},asetpts=PTS-STARTPTS,{FORMATO_AUDIO},"
            f"volume={version.musica.volumen_db}dB[mus]",
            "[voz]asplit=2[voz1][voz2]",
            "[mus][voz2]sidechaincompress=threshold=0.03:ratio=8:attack=5:release=300[musd]",
            "[voz1][musd]amix=inputs=2:duration=first:normalize=0[mez]",
        ]
    else:
        filtros.append("[voz]anull[mez]")
    filtros.append(f"[mez]apad,atrim=end={duracion:.6f}[out]")
    args += ["-filter_complex", ";".join(filtros), "-map", "[out]",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", salida]
    ffmpeg.ejecutar(args, cwd=cwd)


def medir_loudness(entrada: str, cwd: Path) -> dict | None:
    """Primera pasada de loudnorm. None si el audio es silencio (no medible)."""
    r = ffmpeg.ejecutar(["-i", entrada, "-vn", "-af", f"loudnorm={LOUDNORM}:print_format=json",
                         "-f", "null", "-"], cwd=cwd)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if not m:
        raise ffmpeg.ErrorFFmpeg("loudnorm no devolvió la medición de sonoridad.")
    datos = json.loads(m.group(0))
    try:
        valores = {k: float(datos[k]) for k in
                   ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    except (KeyError, ValueError):
        return None
    if not all(math.isfinite(v) for v in valores.values()):
        return None
    return valores


def filtro_loudnorm(medida: dict | None) -> str:
    if medida is None:
        return "aresample=48000"
    return (f"loudnorm={LOUDNORM}:measured_I={medida['input_i']}:"
            f"measured_TP={medida['input_tp']}:measured_LRA={medida['input_lra']}:"
            f"measured_thresh={medida['input_thresh']}:offset={medida['target_offset']}:"
            f"linear=true:print_format=summary,aresample=48000")


OBJETIVO_I = -14.0
TOL_I = 0.3
PICO_MAX = -1.0
PICO_SEGURO = -1.2
LIMITE_ALIMITER = -1.8  # dBFS de muestra; deja margen al rebote del AAC


def medir_ebur128(ruta: Path, cwd: Path | None = None) -> tuple[float | None, float | None]:
    """Sonoridad integrada (LUFS) y pico real (dBTP) con ebur128, igual que la revisión."""
    r = ffmpeg.ejecutar(["-i", ruta, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                        cwd=cwd)
    resumen = r.stderr.rsplit("Summary:", 1)[-1]
    i = re.search(r"\bI:\s*(-?[\d.]+|-inf)\s*LUFS", resumen)
    p = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", resumen)
    num = lambda m: float(m.group(1)) if m and m.group(1) != "-inf" else None  # noqa: E731
    return num(i), num(p)


def _necesita_correccion(i: float | None, pico: float | None) -> bool:
    if i is None:
        return False  # silencio: nada que corregir
    return abs(i - OBJETIVO_I) > TOL_I or (pico is not None and pico > PICO_MAX)


def _filtro_correccion(ganancia: float, pico: float | None) -> str:
    filtro = f"volume={ganancia:.2f}dB"
    if pico is not None and pico + ganancia > PICO_SEGURO:
        limite = 10 ** (LIMITE_ALIMITER / 20)
        filtro += (f",aresample=192000,alimiter=limit={limite:.4f}:level=false:"
                   f"attack=1:release=50,aresample=48000")
    return filtro


def _medir_con_filtro(ruta: Path, filtro: str) -> float | None:
    r = ffmpeg.ejecutar(["-i", ruta, "-vn", "-af", f"{filtro},ebur128=peak=true",
                         "-f", "null", "-"])
    m = re.search(r"\bI:\s*(-?[\d.]+)\s*LUFS", r.stderr.rsplit("Summary:", 1)[-1])
    return float(m.group(1)) if m else None


def corregir_sonoridad(ruta: Path, temporal: Path) -> tuple[float | None, float | None]:
    """Mide `ruta` como la revisión (ebur128) y, si se desvía de -14 LUFS / -1 dBTP,
    corrige solo el audio con el vídeo copiado. Si la ganancia necesaria haría pasar el
    pico de -1,2 dBTP se añade un limitador; como el limitador baja la sonoridad, la
    ganancia previa se reajusta midiendo la cadena sin codificar (pocas pasadas rápidas).
    Devuelve (I, pico) medidos en el archivo final."""
    ruta, temporal = Path(ruta), Path(temporal)
    i, pico = medir_ebur128(ruta)
    if not _necesita_correccion(i, pico):
        return i, pico
    ganancia = OBJETIVO_I - i
    filtro = _filtro_correccion(ganancia, pico)
    for _ in range(4):
        if "alimiter" not in filtro:
            break  # ganancia pura: el resultado es predecible
        medido = _medir_con_filtro(ruta, filtro)
        if medido is None or abs(medido - OBJETIVO_I) <= 0.1:
            break
        ganancia += OBJETIVO_I - medido
        filtro = _filtro_correccion(ganancia, pico)
    try:
        ffmpeg.ejecutar(["-i", ruta, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                         "-af", filtro, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                         "-movflags", "+faststart", temporal])
        temporal.replace(ruta)
    finally:
        temporal.unlink(missing_ok=True)
    return medir_ebur128(ruta)
