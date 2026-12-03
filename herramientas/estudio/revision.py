"""Revisión de calidad: comprobaciones objetivas + fotogramas para revisión visual."""
from __future__ import annotations

import difflib
import json
import re
import shutil
import unicodedata
from pathlib import Path

from . import ffmpeg
from .montaje import VersionMontaje, limite_version
from .render import FORMATOS, frames_cortes
from .render_audio import medir_ebur128
from .rutas import Pieza, ruta_escribible
from .subtitulos import agrupar, cargar_subtitulos

LUFS_OBJETIVO = (-15.0, -13.0)
TRUE_PEAK_MAX = -1.0
TOL_PICO = 0.1
TOL_DURACION = 0.05
MIN_SIMILITUD = 0.85
SILENCIO_MAX = 1.5
# Hojas de contacto: una imagen por entregable con miniaturas rotuladas con su segundo.
MAX_POR_HOJA = 24
COLUMNAS = {"9x16": 6, "4x5": 6, "16x9": 4}
ANCHO_MINIATURA = {"9x16": 270, "4x5": 270, "16x9": 360}
# Formato cuyo entregable lleva los fotogramas de subtítulos (uno por versión).
PREFERENCIA_SUBTITULOS = ("9x16", "4x5", "16x9")


def _palabras(texto: str) -> list[str]:
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = "".join(c if c.isalnum() or c.isspace() else " " for c in t)
    return t.split()


def similitud_guion(texto_final: str, texto_guion: str) -> float | None:
    """Fracción de lo dicho en el vídeo que sigue al guion (None si no hay habla)."""
    final, guion = _palabras(texto_final), _palabras(texto_guion)
    if not final:
        return None
    m = difflib.SequenceMatcher(None, final, guion, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks()) / len(final)


def _medir_audio(ruta: Path) -> tuple[float | None, float | None]:
    return medir_ebur128(ruta)


def _silencios_largos(ruta: Path, limite: float) -> list[float]:
    r = ffmpeg.ejecutar(["-i", ruta, "-vn", "-af",
                         f"silencedetect=noise=-40dB:d={SILENCIO_MAX}", "-f", "null", "-"])
    inicios = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", r.stderr)]
    return [s for s in inicios if s <= limite]


def _tiempos_fotogramas(version: VersionMontaje, fps: int, dur: float, subs: Path,
                        duracion_cortinilla: float,
                        con_subtitulos: bool = True) -> list[tuple[float, str]]:
    """(segundo, etiqueta): ±0,2 s de cada corte, mitad de cada grupo de subtítulos (si
    `con_subtitulos`) e inicio de la cortinilla."""
    tiempos, acum = [], 0
    for n in frames_cortes(version, fps)[:-1]:
        acum += n
        borde = acum / fps
        tiempos += [(borde - 0.2, "corte"), (borde + 0.2, "corte")]
    if con_subtitulos and subs.is_file():
        for g in agrupar(cargar_subtitulos(subs)):
            tiempos.append(((g[0].inicio + g[-1].fin) / 2, "sub"))
    tiempos.append((dur - duracion_cortinilla + 0.1, "cortinilla"))
    tope = max(dur - 0.05, 0.0)
    return sorted((min(max(t, 0.0), tope), e) for t, e in tiempos)


def _miniatura(ruta: Path, t: float, etiqueta: str, ancho: int, destino: str, cwd: Path,
               fuente: str | None) -> None:
    escala = f"scale={ancho}:-2"
    rotulo = (f"drawtext=text='{t:.2f} s {etiqueta}':x=8:y=h-th-10:"
              f"fontsize={max(14, ancho // 11)}:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=6"
              + (f":fontfile={fuente}" if fuente else ""))
    base = ["-ss", f"{t:.3f}", "-i", ruta, "-frames:v", "1", "-q:v", "3"]
    try:
        ffmpeg.ejecutar([*base, "-vf", f"{escala},{rotulo}", destino], cwd=cwd)
    except ffmpeg.ErrorFFmpeg:
        # Sin fuente utilizable para drawtext: miniatura sin rótulo.
        ffmpeg.ejecutar([*base, "-vf", escala, destino], cwd=cwd)


def hojas_de_contacto(pieza: Pieza, ruta: Path, tiempos: list[tuple[float, str]],
                      formato: str, carpeta: Path, fuente: Path | None = None) -> list[str]:
    """Escribe `carpeta`/hoja_N.jpg (como mucho MAX_POR_HOJA miniaturas por hoja, cada
    una rotulada con su segundo) y devuelve sus rutas. Borra las hojas anteriores."""
    carpeta = ruta_escribible(pieza, carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    for viejo in list(carpeta.glob("hoja_*.jpg")) + list(carpeta.glob("f*_*s.jpg")):
        ruta_escribible(pieza, viejo).unlink()
    tmp = ruta_escribible(pieza, carpeta / "miniaturas")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    nombre_fuente = None
    if fuente is not None and Path(fuente).is_file():
        nombre_fuente = "fuente" + Path(fuente).suffix.lower()
        shutil.copyfile(fuente, tmp / nombre_fuente)
    ancho, cols = ANCHO_MINIATURA.get(formato, 270), COLUMNAS.get(formato, 6)
    hojas = []
    try:
        for k in range(0, len(tiempos), MAX_POR_HOJA):
            lote = tiempos[k:k + MAX_POR_HOJA]
            n = k // MAX_POR_HOJA + 1
            for j, (t, etiqueta) in enumerate(lote):
                _miniatura(Path(ruta).resolve(), t, etiqueta, ancho, f"h{n}_{j:02d}.jpg", tmp,
                           nombre_fuente)
            c = min(cols, len(lote))
            filas = -(-len(lote) // c)
            ffmpeg.ejecutar(["-framerate", "1", "-i", f"h{n}_%02d.jpg", "-vf",
                             f"tile={c}x{filas}:padding=6:margin=6:color=gray",
                             "-frames:v", "1", "-q:v", "3", f"hoja_{n}.jpg"], cwd=tmp)
            destino = ruta_escribible(pieza, carpeta / f"hoja_{n}.jpg")
            (tmp / f"hoja_{n}.jpg").replace(destino)
            hojas.append(str(destino))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return hojas


def revisar_entregable(pieza: Pieza, ruta: Path, version: VersionMontaje,
                       nombre_version: str, formato: str, transcriptor, texto_guion: str,
                       duracion_cortinilla: float, con_subtitulos: bool = True,
                       fuente: Path | None = None) -> dict:
    ruta = Path(ruta)
    info = ffmpeg.sondear(ruta)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"]["duration"])
    res = [int(video["width"]), int(video["height"])]
    ancho, alto, _ = FORMATOS[formato]
    problemas: list[str] = []
    if res != [ancho, alto]:
        problemas.append(f"La resolución es {res[0]}×{res[1]} y debería ser {ancho}×{alto}.")
    limite = limite_version(nombre_version)
    if limite is not None and dur > limite + TOL_DURACION:
        problemas.append(f"La duración es {dur:.1f} s y supera el límite de {limite:g} s.")

    lufs, pico = _medir_audio(ruta)
    if lufs is None or not LUFS_OBJETIVO[0] <= lufs <= LUFS_OBJETIVO[1]:
        problemas.append(f"El volumen es {lufs} LUFS; debe estar entre -15 y -13 LUFS.")
    if pico is not None and pico > TRUE_PEAK_MAX + TOL_PICO:
        problemas.append(f"El pico real es {pico:.1f} dBTP; debe ser ≤ -1,0 dBTP.")

    carpeta = ruta_escribible(pieza, pieza.trabajo / "revision" / ruta.stem)
    carpeta.mkdir(parents=True, exist_ok=True)
    wav = carpeta / "audio.wav"
    ffmpeg.ejecutar(["-i", ruta, "-vn", "-ac", "1", "-ar", "16000", wav])
    dicho = " ".join(p.texto for p in transcriptor.transcribir(wav))
    sim = similitud_guion(dicho, texto_guion)
    if sim is not None and sim < MIN_SIMILITUD:
        problemas.append(f"Lo hablado sigue el guion solo en un {sim:.0%} "
                         f"(mínimo {MIN_SIMILITUD:.0%}).")

    for s in _silencios_largos(ruta, dur - duracion_cortinilla):
        problemas.append(f"Hay un silencio de más de {SILENCIO_MAX:g} s hacia {s:.1f} s.")

    subs = pieza.trabajo / f"subtitulos_{nombre_version}.json"
    fps = round(_fps(video))
    tiempos = _tiempos_fotogramas(version, fps, dur, subs, duracion_cortinilla,
                                  con_subtitulos)
    hojas = hojas_de_contacto(pieza, ruta, tiempos, formato, carpeta, fuente)
    return {"ok": not problemas, "problemas": problemas, "resolucion": res,
            "duracion": dur, "lufs": lufs, "true_peak": pico, "similitud_guion": sim,
            "tiempos": [round(t, 2) for t, _ in tiempos], "hojas": hojas}


def _fps(video: dict) -> float:
    n, _, d = str(video.get("r_frame_rate", "30/1")).partition("/")
    return float(n) / float(d or 1)


def revisar_todo(pieza: Pieza, montaje, transcriptor, texto_guion: str,
                 duracion_cortinilla: float, fuente: Path | None = None) -> dict:
    """Revisa cada <version>_<formato>.mp4. Los fotogramas de subtítulos (iguales en
    todos los formatos) solo se sacan en un formato por versión, el 9x16 si existe."""
    por_version: dict[str, list[tuple[str, Path]]] = {}
    for mp4 in sorted(pieza.entregables.glob("*.mp4")):
        nombre, _, formato = mp4.stem.rpartition("_")
        if nombre in montaje.versiones and formato in FORMATOS:
            por_version.setdefault(nombre, []).append((formato, mp4))
    resultados = {}
    for nombre, lista in por_version.items():
        formatos = [f for f, _ in lista]
        con_subs = min(formatos, key=lambda f: PREFERENCIA_SUBTITULOS.index(f)
                       if f in PREFERENCIA_SUBTITULOS else len(PREFERENCIA_SUBTITULOS))
        for formato, mp4 in lista:
            resultados[mp4.name] = revisar_entregable(
                pieza, mp4, montaje.versiones[nombre], nombre, formato, transcriptor,
                texto_guion, duracion_cortinilla, con_subtitulos=formato == con_subs,
                fuente=fuente)
    informe = {"ok": all(r["ok"] for r in resultados.values()), "entregables": resultados}
    destino = ruta_escribible(pieza, pieza.trabajo / "revision.json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    return informe


def contar_iteracion(pieza: Pieza) -> int:
    ruta = ruta_escribible(pieza, pieza.trabajo / "iteraciones.txt")
    try:
        n = int(ruta.read_text(encoding="utf-8").strip() or 0)
    except (FileNotFoundError, ValueError):
        n = 0
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(str(n + 1), encoding="utf-8")
    return n + 1


def mover_a_revisar(pieza: Pieza) -> None:
    if not pieza.entregables.is_dir():
        return
    destino = ruta_escribible(pieza, pieza.revisar)
    destino.mkdir(parents=True, exist_ok=True)
    for f in sorted(pieza.entregables.iterdir()):
        if f.is_file():
            shutil.move(str(f), str(ruta_escribible(pieza, destino / f.name)))


def versionar_entregables(pieza: Pieza) -> Path | None:
    if not pieza.entregables.is_dir():
        return None
    n = 1
    while (pieza.raiz / f"entregables_v{n}").exists():
        n += 1
    destino = ruta_escribible(pieza, pieza.raiz / f"entregables_v{n}")
    ruta_escribible(pieza, pieza.entregables)
    pieza.entregables.rename(destino)
    return destino
