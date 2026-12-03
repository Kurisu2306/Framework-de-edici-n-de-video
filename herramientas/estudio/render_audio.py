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
