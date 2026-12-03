"""Normalización a CFR y generación de proxies (con caché por mtime)."""
from __future__ import annotations

import copy
import functools
import shutil
import subprocess
from pathlib import Path

from . import ffmpeg
from .inventario import Camara, Inventario
from .rutas import Pieza, ruta_escribible

LADO_PROXY = 360
LADO_MAX_NORMALIZADO = 1920  # nunca se sube de resolución; 4K → 1920 de lado largo
CRF_NORMALIZADO, PRESET_NORMALIZADO = 16, "veryfast"
CRF_PROXY, PRESET_PROXY = 28, "veryfast"
# HDR (HLG/PQ) → SDR BT.709 con tone mapping «hable» (necesita zscale en ffmpeg).
FILTRO_TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                  "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
ETIQUETAS_BT709 = ["-color_primaries", "bt709", "-color_trc", "bt709",
                   "-colorspace", "bt709", "-color_range", "tv"]
FACTOR_ESPACIO = 3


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


@functools.lru_cache(maxsize=1)
def tiene_zscale() -> bool:
    """True si el ffmpeg instalado tiene el filtro zscale (zimg) para el tone mapping."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return False
    return " zscale " in r.stdout


def _generar(pieza: Pieza, cam: Camara, destino: Path, fps: int, extra_vf: str | None,
             crf: int, preset: str, tonemap: bool = False) -> None:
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
    vf = [f"fps={fps}"] + ([FILTRO_TONEMAP] if tonemap else []) + (
        [extra_vf] if extra_vf else [])
    args += ["-vf", ",".join(vf), "-fps_mode", "cfr", "-r", fps, "-g", fps,
             "-c:v", "libx264", "-crf", crf, "-preset", preset, "-pix_fmt", "yuv420p",
             *(ETIQUETAS_BT709 if tonemap else []),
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


def _filtro_normalizado(cam: Camara) -> str | None:
    """Limita el lado largo a 1920 px (el mayor entregable); nunca amplía."""
    if max(cam.ancho, cam.alto) <= LADO_MAX_NORMALIZADO:
        return None
    if cam.ancho >= cam.alto:
        return f"scale={LADO_MAX_NORMALIZADO}:-2"
    return f"scale=-2:{LADO_MAX_NORMALIZADO}"


def aviso_espacio(pieza: Pieza) -> str | None:
    """Aviso si queda menos espacio libre que 3 veces el tamaño del material en bruto."""
    total = sum(p.stat().st_size for p in pieza.bruto.rglob("*") if p.is_file()) \
        if pieza.bruto.is_dir() else 0
    if not total:
        return None
    libre = shutil.disk_usage(pieza.raiz).free
    if libre >= FACTOR_ESPACIO * total:
        return None
    gb = lambda n: f"{n / 1024 ** 3:.1f} GB"  # noqa: E731
    return (f"Queda poco espacio en el disco: {gb(libre)} libres y el material en bruto "
            f"ocupa {gb(total)} (se recomienda al menos {gb(FACTOR_ESPACIO * total)} libres "
            f"para normalizar y renderizar). Libera espacio si el proceso falla.")


def normalizar(pieza: Pieza, inv: Inventario) -> Inventario:
    """Devuelve una copia del inventario con `normalizado` y `proxy` rellenados."""
    fps = fps_salida(inv)
    res = copy.deepcopy(inv)
    for clip in res.clips:
        for orient, cam in clip.camaras.items():
            nombre = f"{clip.id}_{orient}.mp4"
            norm = pieza.trabajo / "normalizado" / nombre
            prox = pieza.trabajo / "proxies" / nombre
            tonemap = cam.hdr and tiene_zscale()
            if cam.hdr and not tonemap:
                res.avisos.append(
                    f"{cam.ruta.name}: está grabado en HDR y este FFmpeg no tiene «zscale» "
                    f"para convertirlo a SDR; los colores pueden verse lavados. Instala una "
                    f"compilación completa de FFmpeg (instalar.cmd) y vuelve a «preparar».")
            if not _vigente(norm, cam.ruta):
                _generar(pieza, cam, norm, fps, _filtro_normalizado(cam),
                         CRF_NORMALIZADO, PRESET_NORMALIZADO, tonemap)
            if not _vigente(prox, cam.ruta):
                _generar(pieza, cam, prox, fps, _filtro_proxy(cam), CRF_PROXY,
                         PRESET_PROXY, tonemap)
            cam.normalizado, cam.proxy = norm, prox
    return res
