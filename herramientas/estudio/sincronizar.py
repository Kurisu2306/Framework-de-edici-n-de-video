"""Sincronización de cámaras por correlación cruzada de la envolvente de audio."""
from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.signal import correlate

from .ffmpeg import ErrorFFmpeg
from .inventario import Inventario

TASA = 8000
VENTANA = 0.010          # s por muestra de la envolvente
UMBRAL_CONFIANZA = 0.3
EXCLUSION = 0.2          # s alrededor del pico principal al buscar el segundo


def _audio_mono(ruta: Path) -> np.ndarray:
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(ruta), "-vn", "-ac", "1",
           "-ar", str(TASA), "-f", "s16le", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True)
    except FileNotFoundError as e:
        raise ErrorFFmpeg("No se encontró ffmpeg. Instala FFmpeg y añádelo al PATH.") from e
    if r.returncode != 0:
        cola = r.stderr.decode("utf-8", "replace").strip()
        raise ErrorFFmpeg(f"No se pudo extraer el audio de {ruta}:\n{cola}")
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float64) / 32768.0


def _envolvente(x: np.ndarray) -> np.ndarray:
    n = int(TASA * VENTANA)
    k = len(x) // n
    if k == 0:
        return np.zeros(0)
    e = np.sqrt(np.mean(x[:k * n].reshape(k, n) ** 2, axis=1))
    e = e - e.mean()
    norma = np.linalg.norm(e)
    return e / norma if norma > 0 else e


def calcular_desfase(ref: Path, otra: Path, max_desfase: float = 10.0) -> tuple[float, float]:
    """(desfase en s, confianza 0-1). Positivo = el evento aparece más tarde en `otra`."""
    a, b = _envolvente(_audio_mono(ref)), _envolvente(_audio_mono(otra))
    if len(a) < 3 or len(b) < 3 or not a.any() or not b.any():
        return 0.0, 0.0
    corr = correlate(b, a, mode="full", method="fft")
    lags = np.arange(-(len(a) - 1), len(b))
    maxl = int(round(max_desfase / VENTANA))
    sel = np.abs(lags) <= maxl
    corr, lags = corr[sel], lags[sel]
    i = int(np.argmax(corr))
    pico = corr[i]
    if pico <= 0:
        return 0.0, 0.0
    frac = 0.0
    if 0 < i < len(corr) - 1:           # interpolación parabólica del pico
        y0, y1, y2 = corr[i - 1], corr[i], corr[i + 1]
        den = y0 - 2 * y1 + y2
        if den < 0:
            frac = float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5))
    desfase = (lags[i] + frac) * VENTANA
    fuera = np.abs(lags - lags[i]) > int(round(EXCLUSION / VENTANA))
    segundo = float(corr[fuera].max()) if fuera.any() else 0.0
    segundo = max(segundo, 0.0)
    confianza = float(np.clip(1.0 - segundo / pico, 0.0, 1.0))
    return float(desfase), confianza


def sincronizar(inv: Inventario) -> Inventario:
    """Devuelve un inventario nuevo con `Clip.desfases` rellenados (ref = 0.0)."""
    nuevo = Inventario(
        clips=[], locuciones=list(inv.locuciones), musica=list(inv.musica),
        sin_clasificar=list(inv.sin_clasificar), avisos=list(inv.avisos))
    for clip in inv.clips:
        ref = clip.referencia
        desf = {ref: 0.0}
        if len(clip.camaras) >= 2:
            fuente = lambda c: c.normalizado or c.ruta  # noqa: E731
            for orient, cam in clip.camaras.items():
                if orient == ref:
                    continue
                d, conf = calcular_desfase(fuente(clip.camaras[ref]), fuente(cam))
                desf[orient] = d
                if conf < UMBRAL_CONFIANZA:
                    nuevo.avisos.append(
                        f"{clip.id}: sincronización dudosa entre cámaras "
                        f"(confianza {conf:.2f}); revisar a mano")
        nuevo.clips.append(replace(clip, desfases=desf,
                                   camaras=dict(clip.camaras)))
    return nuevo
