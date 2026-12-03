"""Render de entregables: cortes → subtítulos + logo → cortinilla → loudnorm.

Todo el trabajo intermedio va a `_trabajo/render/<version>_<formato>/`; ffmpeg se
ejecuta con `cwd` ahí y los filtros solo ven nombres relativos ASCII (copias), de
modo que rutas de Windows con espacios, acentos o `C:` no rompen los filtergraphs.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import ffmpeg
from .analisis import Palabra, cargar_analisis
from .config import Config, Marca
from .inventario import MARCA_APROBADO, Camara, Clip, Inventario
from .montaje import Montaje, VersionMontaje
from .normalizar import fps_salida
from .render_audio import (FORMATO_AUDIO, corregir_sonoridad, filtro_loudnorm,
                           medir_loudness, mezclar)
from .rutas import Pieza, ruta_escribible
from .subtitulos import (agrupar, cargar_subtitulos, escribir_ass, escribir_srt,
                         generar_subtitulos)

FORMATOS = {"9x16": (1080, 1920, "vertical"), "4x5": (1080, 1350, "vertical"),
            "16x9": (1920, 1080, "horizontal")}
FUNDIDO = 0.015
POSICIONES_LOGO = {
    "arriba_derecha": ("main_w-overlay_w-{m}", "{y}"),
    "arriba_izquierda": ("{m}", "{y}"),
    "abajo_derecha": ("main_w-overlay_w-{m}", "main_h-overlay_h-{y}"),
    "abajo_izquierda": ("{m}", "main_h-overlay_h-{y}"),
}
# Archivos que escribe el estudio en entregables/ (los demás no se tocan nunca).
_RE_MP4 = re.compile(r"^(?P<v>.+)_(?P<f>" + "|".join(map(re.escape, FORMATOS)) + r")\.mp4$")
_RE_PROYECTO = re.compile(r"^(?P<v>.+)_(?:premiere|resolve)_(?:vertical|horizontal)"
                          r"\.(?:xml|fcpxml)$")

CODEC_VIDEO = ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p"]
CODEC_INTERMEDIO = ["-c:v", "libx264", "-crf", "14", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p"]


def _formato(formato: str) -> tuple[int, int, str]:
    if formato not in FORMATOS:
        raise ValueError(f"Formato desconocido '{formato}'. Usa: {', '.join(FORMATOS)}.")
    return FORMATOS[formato]


def _orientacion_para(clip: Clip, formato: str) -> tuple[str, str]:
    preferida = _formato(formato)[2]
    if preferida in clip.camaras:
        return preferida, "directo"
    otra = "horizontal" if preferida == "vertical" else "vertical"
    if otra in clip.camaras:
        return otra, "recorte"
    raise ValueError(f"El clip {clip.id} no tiene ninguna cámara utilizable.")


def camara_para(clip: Clip, formato: str) -> tuple[Camara, str]:
    """Cámara para el formato y modo: "directo" o "recorte" (reencuadre desde la otra)."""
    orient, modo = _orientacion_para(clip, formato)
    return clip.camaras[orient], modo


def _escalar(ancho: int, alto: int, fps: int) -> str:
    return (f"scale={ancho}:{alto}:force_original_aspect_ratio=increase,"
            f"crop={ancho}:{alto},setsar=1,fps={fps}")


def _tiene_audio(ruta: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in ffmpeg.sondear(ruta)["streams"])


def _duracion_video(ruta: Path) -> float:
    info = ffmpeg.sondear(ruta)
    for s in info["streams"]:
        if s.get("codec_type") == "video" and s.get("duration"):
            return float(s["duration"])
    return float(info["format"]["duration"])


def _palabras_version(pieza: Pieza, nombre: str, version: VersionMontaje) -> list[Palabra]:
    """Subtítulos de la versión. generar_subtitulos conserva el JSON si es más nuevo que
    montaje.json (correcciones a mano) y lo regenera si el montaje cambió después."""
    return cargar_subtitulos(generar_subtitulos(pieza, nombre, version, cargar_analisis(pieza)))


def frames_cortes(version: VersionMontaje, fps: int) -> list[int]:
    """Frames por corte con bordes acumulados redondeados: el error frente a la línea de
    tiempo del montaje nunca supera medio frame, aunque haya muchos cortes."""
    frames, t = [], 0.0
    for i, c in enumerate(version.cortes, 1):
        ini = t
        t += c.salida - c.entrada
        n = round(t * fps) - round(ini * fps)
        if n < 1:
            raise ValueError(f"Corte {i} ({c.clip}): dura {c.salida - c.entrada:.3f} s, "
                             f"menos de un frame a {fps} fps. Alárgalo o quítalo.")
        frames.append(n)
    return frames


def _normalizado(clip: Clip, orient: str) -> Path:
    norm = clip.camaras[orient].normalizado
    if norm is None or not Path(norm).exists():
        raise ValueError(f"El clip {clip.id} ({orient}) no está normalizado. "
                         f"Ejecuta la normalización antes de renderizar.")
    return Path(norm)


def _plan_cortes(inv: Inventario, version: VersionMontaje, formato: str,
                 fps: int) -> list[dict]:
    """Por corte: imagen de la cámara del formato (con su desfase) y audio de diálogo
    siempre de la cámara de referencia (tiempo del montaje, sin desfase), igual en todos
    los formatos."""
    clips = {c.id: c for c in inv.clips}
    tol = 1.0 / fps
    plan = []
    for i, (corte, n) in enumerate(zip(version.cortes, frames_cortes(version, fps)), 1):
        clip = clips.get(corte.clip)
        if clip is None:
            raise ValueError(f"Corte {i}: el clip {corte.clip} no existe en el inventario.")
        orient, modo = _orientacion_para(clip, formato)
        norm = _normalizado(clip, orient)
        audio = _normalizado(clip, clip.referencia) if corte.audio else None
        desfase = clip.desfases.get(orient, 0.0)
        ini, fin = corte.entrada + desfase, corte.salida + desfase
        dur = clip.camaras[orient].duracion
        if ini < -tol or fin > dur + tol:
            raise ValueError(f"Corte {i}: el tramo [{ini:.2f}, {fin:.2f}] s queda fuera de la "
                             f"cámara {orient} del clip {clip.id} (dura {dur:.2f} s).")
        plan.append({"corte": corte, "fuente": norm, "audio": audio, "modo": modo,
                     "desfase": desfase, "frames": n})
    return plan


def _segmentos(plan: list[dict], ancho: int, alto: int, fps: int, trabajo: Path) -> int:
    """Escribe seg_NNN.mp4 (video) y seg_NNN.wav (audio) por corte; devuelve frames totales."""
    total = 0
    lista_v, lista_a = [], []
    for i, p in enumerate(plan):
        c = p["corte"]
        n = p["frames"]
        d = n / fps
        inicio = max(0.0, c.entrada + p["desfase"])
        args = ["-ss", f"{inicio:.6f}", "-i", p["fuente"]]
        if p["audio"] is not None:
            args += ["-ss", f"{max(0.0, c.entrada):.6f}", "-i", p["audio"]]
        else:
            args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        vid, aud = f"seg_{i:03d}.mp4", f"seg_{i:03d}.wav"
        args += ["-map", "0:v:0", "-vf",
                 _escalar(ancho, alto, fps) + ",tpad=stop_mode=clone:stop_duration=1",
                 "-frames:v", n, *CODEC_INTERMEDIO, "-an", vid,
                 "-map", "1:a:0", "-af",
                 f"{FORMATO_AUDIO},apad,atrim=end={d:.6f},afade=t=in:d={FUNDIDO},"
                 f"afade=t=out:st={max(0.0, d - FUNDIDO):.6f}:d={FUNDIDO}",
                 "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", aud]
        ffmpeg.ejecutar(args, cwd=trabajo)
        lista_v.append(f"file '{vid}'")
        lista_a.append(f"file '{aud}'")
        total += n
    (trabajo / "lista_v.txt").write_text("\n".join(lista_v) + "\n", encoding="utf-8")
    (trabajo / "lista_a.txt").write_text("\n".join(lista_a) + "\n", encoding="utf-8")
    ffmpeg.ejecutar(["-f", "concat", "-i", "lista_v.txt", "-c", "copy", "programa.mp4"],
                    cwd=trabajo)
    ffmpeg.ejecutar(["-f", "concat", "-i", "lista_a.txt", "-c", "copy", "clips.wav"],
                    cwd=trabajo)
    return total


def _copiar(origen: Path, destino: Path) -> str:
    shutil.copyfile(origen, destino)
    return destino.name


def posicion_logo(marca: Marca, formato: str) -> tuple[str, str]:
    """Expresiones x, y del overlay del logo. En vertical el logo nunca entra en la franja
    que tapa la interfaz de TikTok/Reels (zonas_seguras: arriba/abajo). Abajo, además, se
    coloca por encima de la línea de subtítulos para no taparlos."""
    ancho, alto, _ = _formato(formato)
    if marca.logo_posicion not in POSICIONES_LOGO:
        raise ValueError(f"logo_posicion desconocida '{marca.logo_posicion}'. "
                         f"Usa: {', '.join(POSICIONES_LOGO)}.")
    m = round(marca.logo_margen_relativo * ancho)
    zonas = marca.zonas_seguras.get(formato, {})
    lado = "arriba" if marca.logo_posicion.startswith("arriba") else "abajo"
    y = max(m, round(float(zonas.get(lado, 0.0)) * alto))
    if lado == "abajo":
        # Los subtítulos (una línea, tamaño tamano_relativo × ancho) se apoyan en la zona
        # segura inferior: el logo va encima de esa franja, con un margen.
        y = round(float(zonas.get("abajo", 0.0)) * alto) + round(1.6 * marca.tamano_relativo * ancho) + m
    x_expr, y_expr = POSICIONES_LOGO[marca.logo_posicion]
    return x_expr.format(m=m), y_expr.format(y=y)


def _componer(marca: Marca, formato: str, fps: int, duracion: float, cortinilla: str,
              trabajo: Path) -> None:
    """Programa + subtítulos + logo, seguido de la cortinilla → compuesto.mkv."""
    ancho, alto, _ = FORMATOS[formato]
    x, y = posicion_logo(marca, formato)
    ancho_logo = max(2, round(marca.logo_ancho_relativo * ancho))
    n_cort = max(1, round(_duracion_video(trabajo / cortinilla) * fps))
    d_cort = n_cort / fps
    args = ["-i", "programa.mp4", "-i", "mezcla.wav", "-i", "logo.png", "-i", cortinilla]
    if _tiene_audio(trabajo / cortinilla):
        audio_cort = "[3:a]"
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        audio_cort = "[4:a]"
    filtros = [
        "[0:v]subtitles=subs.ass:fontsdir=fuentes[vs]",
        f"[2:v]scale={ancho_logo}:-1[lg]",
        f"[vs][lg]overlay=x={x}:y={y}:format=auto,format=yuv420p,setsar=1[vp]",
        f"[1:a]{FORMATO_AUDIO},apad,atrim=end={duracion:.6f}[ap]",
        f"[3:v]{_escalar(ancho, alto, fps)},tpad=stop_mode=clone:stop_duration=1,"
        f"trim=end_frame={n_cort},setpts=PTS-STARTPTS,format=yuv420p[vc]",
        f"{audio_cort}{FORMATO_AUDIO},apad,atrim=end={d_cort:.6f},asetpts=PTS-STARTPTS[ac]",
        "[vp][ap][vc][ac]concat=n=2:v=1:a=1[v][a]",
    ]
    args += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]",
             *CODEC_VIDEO, "-r", fps, "-c:a", "pcm_s16le", "-ar", "48000", "compuesto.mkv"]
    ffmpeg.ejecutar(args, cwd=trabajo)


def render_entregable(pieza: Pieza, inv: Inventario, montaje: Montaje, nombre_version: str,
                      formato: str, marca: Marca, fps: int, destino: Path) -> Path:
    """Renderiza un entregable (versión × formato) en `destino`. Devuelve la ruta escrita."""
    destino = ruta_escribible(pieza, destino)
    ancho, alto, orient_formato = _formato(formato)
    if nombre_version not in montaje.versiones:
        raise ValueError(f"La versión «{nombre_version}» no está en el montaje "
                         f"(hay: {', '.join(montaje.versiones)}).")
    version = montaje.versiones[nombre_version]
    if not version.cortes:
        raise ValueError(f"La versión «{nombre_version}» no tiene cortes.")
    if marca.logo is None or not Path(marca.logo).is_file():
        raise ValueError("Falta el logo de la marca (marca/logo.png): es obligatorio.")
    cortinilla = marca.cortinillas.get(orient_formato)
    if cortinilla is None or not Path(cortinilla).is_file():
        raise ValueError(f"Falta la cortinilla {orient_formato} de la marca "
                         f"(cortinilla_{orient_formato}.mp4): es obligatoria.")
    plan = _plan_cortes(inv, version, formato, fps)

    trabajo = ruta_escribible(pieza, pieza.trabajo / "render" / f"{nombre_version}_{formato}")
    if trabajo.exists():
        shutil.rmtree(trabajo)
    (trabajo / "fuentes").mkdir(parents=True)
    _copiar(Path(marca.logo), trabajo / "logo.png")
    cort = _copiar(Path(cortinilla), trabajo / f"cortinilla{Path(cortinilla).suffix.lower()}")
    if marca.fuente is not None and Path(marca.fuente).is_file():
        shutil.copyfile(marca.fuente, trabajo / "fuentes" / Path(marca.fuente).name)
    palabras = _palabras_version(pieza, nombre_version, version)
    escribir_ass(agrupar(palabras), formato, marca, trabajo / "subs.ass")

    frames = _segmentos(plan, ancho, alto, fps, trabajo)
    duracion = frames / fps
    mezclar(pieza, inv, version, "clips.wav", duracion, "mezcla.wav", trabajo)
    _componer(marca, formato, fps, duracion, cort, trabajo)

    medida = medir_loudness("compuesto.mkv", trabajo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = ruta_escribible(pieza, destino.with_name(destino.stem + ".parcial.mp4"))
    try:
        ffmpeg.ejecutar(["-i", "compuesto.mkv", "-map", "0:v:0", "-map", "0:a:0",
                         "-c:v", "copy", "-af", filtro_loudnorm(medida),
                         "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                         "-movflags", "+faststart", parcial], cwd=trabajo)
        # loudnorm y ebur128 (la revisión) discrepan en material corto: se mide la
        # salida como la revisión y se corrige solo el audio si se desvía.
        corregir_sonoridad(parcial, ruta_escribible(
            pieza, destino.with_name(destino.stem + ".sonoridad.mp4")))
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)
    return destino


def limpiar_entregables(pieza: Pieza, carpeta: Path, versiones: list[str],
                        formatos: list[str]) -> list[Path]:
    """Antes de renderizar, borra de `carpeta` (sin entrar en subcarpetas) los archivos del
    estudio que no corresponden al encargo actual: vídeos <version>_<formato>.mp4, .srt y
    proyectos de edición de versiones o formatos que ya no se piden, y la marca de
    aprobación (un render nuevo hay que revisarlo y aprobarlo de nuevo)."""
    borrados = []
    if not carpeta.is_dir():
        return borrados
    for f in sorted(carpeta.iterdir()):
        if not f.is_file():
            continue
        m_mp4, m_proy = _RE_MP4.match(f.name), _RE_PROYECTO.match(f.name)
        if f.name == MARCA_APROBADO:
            sobra = True
        elif m_mp4:
            sobra = m_mp4["v"] not in versiones or m_mp4["f"] not in formatos
        elif f.suffix.lower() == ".srt":
            sobra = f.stem not in versiones
        elif m_proy:
            sobra = m_proy["v"] not in versiones
        else:
            sobra = False
        if sobra:
            ruta_escribible(pieza, f).unlink()
            borrados.append(f)
    return borrados


def render_todo(pieza: Pieza, inv: Inventario, montaje: Montaje, cfg: Config, marca: Marca,
                destino_dir: Path, formatos: list[str] | None = None) -> list[Path]:
    """Renderiza todas las versiones × formatos y escribe `<version>.srt`."""
    destino_dir = ruta_escribible(pieza, destino_dir)
    destino_dir.mkdir(parents=True, exist_ok=True)
    formatos = list(formatos or cfg.formatos)
    limpiar_entregables(pieza, destino_dir, list(montaje.versiones), formatos)
    fps = fps_salida(inv)
    escritos: list[Path] = []
    for nombre, version in montaje.versiones.items():
        for formato in formatos:
            escritos.append(render_entregable(pieza, inv, montaje, nombre, formato, marca,
                                              fps, destino_dir / f"{nombre}_{formato}.mp4"))
        srt = ruta_escribible(pieza, destino_dir / f"{nombre}.srt")
        escribir_srt(_palabras_version(pieza, nombre, version), srt)
        escritos.append(srt)
    return escritos
