"""Normalización a CFR y generación de proxies (con caché por mtime)."""
from __future__ import annotations

import copy
from pathlib import Path

from . import ffmpeg
from .inventario import Camara, Inventario
from .rutas import Pieza, ruta_escribible

LADO_PROXY = 360


def fps_salida(inv: Inventario) -> int:
    """25 si todo (o la mayoría) del material es 25/50 fps (±0.5), si no 30."""
    fps = [c.fps for clip in inv.clips for c in clip.camaras.values() if c.fps]
    if not fps:
        return 30
    n25 = sum(1 for f in fps if abs(f - 25) <= 0.5 or abs(f - 50) <= 0.5)
    return 25 if n25 * 2 > len(fps) else 30


def _vigente(salida: Path, origen: Path) -> bool:
    try:
        return salida.stat().st_mtime >= origen.stat().st_mtime
    except OSError:
        return False


def _tiene_audio(ruta: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in ffmpeg.sondear(ruta)["streams"])


def _generar(pieza: Pieza, cam: Camara, destino: Path, fps: int, extra_vf: str | None,
             crf: int, preset: str) -> None:
    destino = ruta_escribible(pieza, destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = ruta_escribible(pieza, destino.with_name(destino.stem + ".parcial.mp4"))
    audio = _tiene_audio(cam.ruta)
    args = ["-i", cam.ruta]
    if not audio:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    # ffmpeg aplica la rotación automáticamente; map_metadata -1 quita el resto
    # de metadatos (incluida la etiqueta `rotate`) para que ancho/alto sean los visibles.
    args += ["-map", "0:v:0", "-map", "0:a:0" if audio else "1:a:0",
             "-map_metadata", "-1"]
    vf = [f"fps={fps}"] + ([extra_vf] if extra_vf else [])
    args += ["-vf", ",".join(vf), "-fps_mode", "cfr", "-r", fps, "-g", fps,
             "-c:v", "libx264", "-crf", crf, "-preset", preset, "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    if not audio:
        args.append("-shortest")
    args += ["-movflags", "+faststart", parcial]
    try:
        ffmpeg.ejecutar(args)
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)


def _filtro_proxy(cam: Camara) -> str | None:
    if min(cam.ancho, cam.alto) <= LADO_PROXY:
        return None
    if cam.ancho >= cam.alto:
        return f"scale=-2:{LADO_PROXY}"
    return f"scale={LADO_PROXY}:-2"


def normalizar(pieza: Pieza, inv: Inventario) -> Inventario:
    """Devuelve una copia del inventario con `normalizado` y `proxy` rellenados."""
    fps = fps_salida(inv)
    res = copy.deepcopy(inv)
    for clip in res.clips:
        for orient, cam in clip.camaras.items():
            nombre = f"{clip.id}_{orient}.mp4"
            norm = pieza.trabajo / "normalizado" / nombre
            prox = pieza.trabajo / "proxies" / nombre
            if not _vigente(norm, cam.ruta):
                _generar(pieza, cam, norm, fps, None, 16, "medium")
            if not _vigente(prox, cam.ruta):
                _generar(pieza, cam, prox, fps, _filtro_proxy(cam), 28, "veryfast")
            cam.normalizado, cam.proxy = norm, prox
    return res
