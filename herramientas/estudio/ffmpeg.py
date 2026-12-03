"""Envoltorios de ffmpeg/ffprobe (siempre con listas, nunca shell=True)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


class ErrorFFmpeg(Exception):
    pass


def sondear(ruta: Path) -> dict:
    """Devuelve el JSON de ffprobe (streams y format)."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(ruta)],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        raise ErrorFFmpeg("No se encontró ffprobe. Instala FFmpeg y añádelo al PATH.") from e
    if r.returncode != 0:
        raise ErrorFFmpeg(f"ffprobe no pudo leer {ruta}:\n{r.stderr.strip()}")
    return json.loads(r.stdout)


def ejecutar(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Ejecuta ffmpeg con `args` (sin el ejecutable). Lanza ErrorFFmpeg si falla."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-y", *[str(a) for a in args]]
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None,
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        raise ErrorFFmpeg("No se encontró ffmpeg. Instala FFmpeg y añádelo al PATH.") from e
    if r.returncode != 0:
        cola = "\n".join(r.stderr.strip().splitlines()[-15:])
        raise ErrorFFmpeg(
            f"FFmpeg falló (código {r.returncode}) con: {' '.join(cmd)}\n{cola}")
    return r
