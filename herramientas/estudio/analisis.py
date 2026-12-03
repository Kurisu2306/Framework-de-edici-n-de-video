"""Análisis de clips y locuciones: transcripción, silencios, planos y fotogramas.

Escribe JSON en `_trabajo/analisis/` que Claude lee para decidir el montaje.
Todos los tiempos están en la línea de tiempo de la cámara de referencia.
"""
from __future__ import annotations

import json
import os
import re
import sys
import sysconfig
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from . import ffmpeg
from .inventario import Clip, Inventario
from .rutas import Pieza, ruta_escribible

SILENCIO_RUIDO = "-35dB"
SILENCIO_DURACION = 0.4
MAX_FOTOGRAMAS = 40
PASO_FOTOGRAMAS = 2.0
ANCHO_FOTOGRAMA = 480


@dataclass
class Palabra:
    texto: str
    inicio: float
    fin: float
    prob: float


class Transcriptor(Protocol):
    def transcribir(self, audio: Path) -> list[Palabra]: ...


def registrar_dlls_nvidia(raices: list[Path] | None = None) -> list[Path]:
    """En Windows, hace visibles las DLL de CUDA instaladas con pip (nvidia-cublas-cu12,
    nvidia-cudnn-cu12: site-packages/nvidia/*/bin). En otros sistemas no hace nada."""
    if sys.platform != "win32":
        return []
    if raices is None:
        rutas = sysconfig.get_paths()
        raices = [Path(rutas["purelib"]), Path(rutas["platlib"])]
    agregadas: list[Path] = []
    for raiz in dict.fromkeys(raices):
        for bin_dir in sorted((Path(raiz) / "nvidia").glob("*/bin")):
            if not bin_dir.is_dir() or bin_dir in agregadas:
                continue
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(str(bin_dir))
                except OSError:
                    continue
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            agregadas.append(bin_dir)
    return agregadas


_ERROR_GPU = re.compile(r"cuda|cudnn|cublas|out of memory|\bgpu\b", re.IGNORECASE)
MODELO_RESERVA = "small"


def _es_error_gpu(e: BaseException) -> bool:
    return bool(_ERROR_GPU.search(f"{type(e).__name__}: {e}"))


class TranscriptorWhisper:
    """faster-whisper; el modelo se importa y carga la primera vez que se usa.

    Si la GPU falla (sin memoria, CUDA/cuDNN ausentes o rotos) al cargar o al
    transcribir, se pasa a CPU con el modelo «small» en int8 y se sigue."""

    def __init__(self, modelo: str, dispositivo: str):
        self.nombre_modelo = modelo
        self.dispositivo = dispositivo
        self._modelo = None

    def _cargar(self):
        if self._modelo is None:
            if self.dispositivo == "cuda":
                registrar_dlls_nvidia()
            from faster_whisper import WhisperModel
            tipo = "float16" if self.dispositivo == "cuda" else "int8"
            self._modelo = WhisperModel(self.nombre_modelo, device=self.dispositivo,
                                        compute_type=tipo)
        return self._modelo

    def _pasar_a_cpu(self, e: BaseException) -> None:
        print(f"Aviso: la GPU no pudo transcribir ({type(e).__name__}: "
              f"{str(e).strip()[:200]}). Se sigue en CPU con el modelo "
              f"«{MODELO_RESERVA}» (más lento).", flush=True)
        self._modelo = None
        self.dispositivo = "cpu"
        self.nombre_modelo = MODELO_RESERVA

    def _transcribir(self, audio: Path) -> list[Palabra]:
        segmentos, _ = self._cargar().transcribe(
            str(audio), language="es", word_timestamps=True, vad_filter=True)
        palabras = []
        for seg in segmentos:
            for p in seg.words or []:
                palabras.append(Palabra(p.word.strip(), round(p.start, 3),
                                        round(p.end, 3), round(p.probability, 3)))
        return palabras

    def transcribir(self, audio: Path) -> list[Palabra]:
        try:
            return self._transcribir(audio)
        except Exception as e:  # noqa: BLE001 - se filtra por el mensaje
            if self.dispositivo == "cpu" or not _es_error_gpu(e):
                raise
            self._pasar_a_cpu(e)
            return self._transcribir(audio)


def _vigente(salida: Path, origen: Path) -> bool:
    try:
        return salida.stat().st_mtime >= origen.stat().st_mtime
    except OSError:
        return False


def _parcial(pieza: Pieza, destino: Path) -> Path:
    """Archivo temporal junto a `destino` (x.parcial.json): si la sesión se corta a
    medias nunca queda un archivo final incompleto que parezca vigente."""
    return ruta_escribible(pieza, destino.with_name(f"{destino.stem}.parcial{destino.suffix}"))


def _es_parcial(ruta: Path) -> bool:
    return ".parcial." in ruta.name


def _leer(json_ruta: Path) -> dict | None:
    """JSON de análisis, o None si no existe o está dañado (se rehace)."""
    try:
        datos = json.loads(json_ruta.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(datos, dict) or not isinstance(datos.get("id"), str):
        return None
    return datos


def _escribir(pieza: Pieza, destino: Path, datos: dict) -> None:
    destino = ruta_escribible(pieza, destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = _parcial(pieza, destino)
    try:
        parcial.write_text(json.dumps(datos, ensure_ascii=False, indent=2),
                           encoding="utf-8")
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)


def _ffmpeg_atomico(pieza: Pieza, args: list, destino: Path) -> None:
    """Ejecuta ffmpeg escribiendo en un .parcial y lo renombra al terminar."""
    parcial = _parcial(pieza, destino)
    try:
        ffmpeg.ejecutar([*args, parcial])
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)


def _extraer_wav(pieza: Pieza, fuente: Path, nombre: str) -> Path:
    destino = ruta_escribible(pieza, pieza.trabajo / "audio" / f"{nombre}.wav")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not _vigente(destino, fuente):
        _ffmpeg_atomico(pieza, ["-i", fuente, "-vn", "-ac", "1", "-ar", "16000",
                                "-c:a", "pcm_s16le"], destino)
    return destino


def detectar_silencios(audio: Path, duracion: float) -> list[list[float]]:
    r = ffmpeg.ejecutar(["-i", audio, "-vn", "-af",
                         f"silencedetect=noise={SILENCIO_RUIDO}:d={SILENCIO_DURACION}",
                         "-f", "null", "-"])
    silencios, inicio = [], None
    for linea in r.stderr.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", linea)
        if m:
            inicio = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end: (-?[\d.]+)", linea)
        if m and inicio is not None:
            silencios.append([round(inicio, 3), round(float(m.group(1)), 3)])
            inicio = None
    if inicio is not None:
        silencios.append([round(inicio, 3), round(duracion, 3)])
    return silencios


def detectar_planos(video: Path, duracion: float) -> list[list[float]]:
    from scenedetect import ContentDetector, detect
    escenas = detect(str(video), ContentDetector())
    planos = [[round(a.get_seconds(), 3), round(b.get_seconds(), 3)]
              for a, b in escenas]
    return planos or [[0.0, round(duracion, 3)]]


def _tiempos_fotogramas(planos: list[list[float]], duracion: float) -> list[float]:
    tiempos = {round(p[0], 2) for p in planos}
    t = 0.0
    while t < duracion:
        tiempos.add(round(t, 2))
        t += PASO_FOTOGRAMAS
    tope = max(0.0, duracion - 0.1)
    orden = sorted({min(t, round(tope, 2)) for t in tiempos})
    if len(orden) > MAX_FOTOGRAMAS:
        paso = (len(orden) - 1) / (MAX_FOTOGRAMAS - 1)
        orden = [orden[round(i * paso)] for i in range(MAX_FOTOGRAMAS)]
    return orden


def extraer_fotogramas(pieza: Pieza, video: Path, clip_id: str,
                       tiempos: list[float]) -> list[dict]:
    carpeta = ruta_escribible(pieza, pieza.trabajo / "fotogramas" / clip_id)
    carpeta.mkdir(parents=True, exist_ok=True)
    res = []
    for t in tiempos:
        destino = ruta_escribible(pieza, carpeta / f"t_{t:.2f}.jpg")
        if not _vigente(destino, video):
            _ffmpeg_atomico(pieza, ["-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
                                    "-vf", f"scale='min({ANCHO_FOTOGRAMA},iw)':-2",
                                    "-q:v", "3"], destino)
        if destino.exists():
            res.append({"t": t, "ruta": destino.relative_to(
                pieza.raiz.resolve()).as_posix()})
    return res


def _base(pieza: Pieza, id_: str, fuente_audio: Path, duracion: float,
          transcriptor: Transcriptor, nombre_wav: str) -> dict:
    wav = _extraer_wav(pieza, fuente_audio, nombre_wav)
    palabras = transcriptor.transcribir(wav)
    return {
        "id": id_,
        "duracion": round(duracion, 3),
        "palabras": [asdict(p) for p in palabras],
        "texto": " ".join(p.texto for p in palabras),
        "silencios": detectar_silencios(wav, duracion),
    }


def analizar_clip(pieza: Pieza, clip: Clip, transcriptor: Transcriptor) -> dict:
    cam = clip.camaras[clip.referencia]
    salida = pieza.trabajo / "analisis" / f"{clip.id}.json"
    if _vigente(salida, cam.ruta):
        previo = _leer(salida)
        if previo is not None and previo["id"] == clip.id:
            return previo
    audio = cam.normalizado or cam.ruta
    video = cam.proxy or cam.normalizado or cam.ruta
    datos = _base(pieza, clip.id, audio, cam.duracion, transcriptor, clip.id)
    datos = {"id": datos["id"], "escena": clip.escena, "toma": clip.toma,
             **{k: v for k, v in datos.items() if k != "id"}}
    datos["planos"] = detectar_planos(video, cam.duracion)
    datos["fotogramas"] = extraer_fotogramas(
        pieza, video, clip.id, _tiempos_fotogramas(datos["planos"], cam.duracion))
    _escribir(pieza, salida, datos)
    return datos


def nombre_locucion(id_: str) -> str:
    """Nombre de archivo (sin extensión) para el análisis de una locución, a partir de su
    id completo con extensión y subcarpetas: «locucion/vo.wav» → «locucion_vo_wav».
    Así vo.wav y vo.mp3 (o a/vo.wav y b/vo.wav) no se pisan."""
    base = id_[len("locucion/"):] if id_.startswith("locucion/") else id_
    return "locucion_" + re.sub(r"[^\w-]", "_", base, flags=re.ASCII)


def analizar_audio(pieza: Pieza, ruta: Path, transcriptor: Transcriptor) -> dict:
    ruta = Path(ruta)
    try:
        id_ = ruta.resolve().relative_to(pieza.raiz.resolve()).as_posix()
    except ValueError:
        id_ = ruta.name
    nombre = nombre_locucion(id_)
    salida = pieza.trabajo / "analisis" / f"{nombre}.json"
    if _vigente(salida, ruta):
        previo = _leer(salida)
        if previo is not None and previo["id"] == id_:
            return previo
    duracion = float(ffmpeg.sondear(ruta)["format"]["duration"])
    datos = _base(pieza, id_, ruta, duracion, transcriptor, nombre)
    _escribir(pieza, salida, datos)
    return datos


def analizar_pieza(pieza: Pieza, inv: Inventario,
                   transcriptor: Transcriptor) -> list[dict]:
    res = [analizar_clip(pieza, clip, transcriptor) for clip in inv.clips]
    res += [analizar_audio(pieza, ruta, transcriptor) for ruta in inv.locuciones]
    return res


def cargar_analisis(pieza: Pieza) -> dict[str, dict]:
    carpeta = pieza.trabajo / "analisis"
    if not carpeta.exists():
        return {}
    out = {}
    for f in sorted(carpeta.glob("*.json")):
        if _es_parcial(f):
            continue  # restos de una sesión cortada
        d = _leer(f)
        if d is None:
            print(f"Aviso: el análisis {f.name} está dañado y se ignora; "
                  f"ejecuta «preparar» para rehacerlo.")
            continue
        out[d["id"]] = d
    return out
