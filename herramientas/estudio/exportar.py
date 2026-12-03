"""Exportación del montaje a proyectos de Premiere (FCP7 XML) y DaVinci Resolve (FCPXML).

Las líneas de tiempo referencian los ORIGINALES de `bruto/` (no los normalizados), para
que un editor pueda retocar el montaje. No incluyen cortinilla, subtítulos ni logo.
"""
from __future__ import annotations

from pathlib import Path

import opentimelineio as otio

from . import ffmpeg
from .inventario import Camara, Clip, Inventario
from .montaje import Montaje, VersionMontaje
from .render import frames_cortes
from .rutas import Pieza, ruta_escribible

ORIENTACIONES = ("vertical", "horizontal")


def _rt(segundos: float, fps: int) -> otio.opentime.RationalTime:
    return otio.opentime.RationalTime(round(segundos * fps), fps)


def _rango(ini: float, dur_frames: int, fps: int) -> otio.opentime.TimeRange:
    return otio.opentime.TimeRange(_rt(ini, fps), otio.opentime.RationalTime(dur_frames, fps))


def _referencia(ruta: Path, duracion: float, fps: int) -> otio.schema.ExternalReference:
    return otio.schema.ExternalReference(
        target_url=Path(ruta).resolve().as_uri(),
        available_range=_rango(0.0, max(1, round(duracion * fps)), fps))


def _camara(clip: Clip, orient: str) -> tuple[Camara, str]:
    """Cámara de la orientación pedida o, si falta, la otra (con su propio desfase)."""
    if orient in clip.camaras:
        return clip.camaras[orient], orient
    otra = "horizontal" if orient == "vertical" else "vertical"
    if otra in clip.camaras:
        return clip.camaras[otra], otra
    raise ValueError(f"El clip {clip.id} no tiene ninguna cámara utilizable.")


def _buscar(candidatos: list[Path], archivo: str, que: str) -> Path:
    rel = Path(archivo).as_posix()
    for p in candidatos:
        if p.as_posix().endswith("/" + rel) or p.as_posix() == rel:
            return p
    raise ValueError(f"{que}: no encuentro «{archivo}» en el inventario.")


def _duracion_audio(ruta: Path) -> float:
    return float(ffmpeg.sondear(ruta)["format"]["duration"])


def _hueco(frames: int, fps: int) -> otio.schema.Gap:
    return otio.schema.Gap(source_range=_rango(0.0, frames, fps))


def timeline_otio(inv: Inventario, version: VersionMontaje, nombre: str, fps: int,
                  orientacion: str) -> otio.schema.Timeline:
    if orientacion not in ORIENTACIONES:
        raise ValueError(f"Orientación desconocida «{orientacion}». Usa vertical u horizontal.")
    clips = {c.id: c for c in inv.clips}
    v1 = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    a1 = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    total = 0
    for i, (corte, n) in enumerate(zip(version.cortes, frames_cortes(version, fps)), 1):
        clip = clips.get(corte.clip)
        if clip is None:
            raise ValueError(f"Corte {i}: el clip {corte.clip} no existe en el inventario.")
        cam, orient = _camara(clip, orientacion)
        ini = corte.entrada + clip.desfases.get(orient, 0.0)
        rango = _rango(ini, n, fps)
        for pista, nom in ((v1, f"{clip.id}"), (a1, f"{clip.id} audio")):
            if pista is a1 and not corte.audio:
                pista.append(_hueco(n, fps))
                continue
            pista.append(otio.schema.Clip(
                name=nom, source_range=rango,
                media_reference=_referencia(cam.ruta, cam.duracion, fps)))
        total += n

    pistas = [v1, a1]
    # Locución: pistas A2, A2b... (una pista extra solo si hay tramos solapados).
    carriles: list[list[tuple[int, int, otio.schema.Clip]]] = []
    for j, t in enumerate(sorted(version.locucion, key=lambda t: t.en), 1):
        if t.archivo.startswith("clip:"):
            cid = t.archivo[5:]
            clip = clips.get(cid)
            if clip is None:
                raise ValueError(f"Locución «{t.archivo}»: el clip {cid} no existe.")
            cam, orient = _camara(clip, clip.referencia)
            ruta, dur = cam.ruta, cam.duracion
            ini = t.entrada + clip.desfases.get(orient, 0.0)
        else:
            ruta = _buscar(inv.locuciones, t.archivo, "Locución")
            dur, ini = _duracion_audio(ruta), t.entrada
        n = max(1, round((t.salida - t.entrada) * fps))
        pos = round(t.en * fps)
        c = otio.schema.Clip(name=f"locución {j}: {t.archivo}", source_range=_rango(ini, n, fps),
                             media_reference=_referencia(ruta, dur, fps))
        for carril in carriles:
            if carril[-1][1] <= pos:
                carril.append((pos, pos + n, c))
                break
        else:
            carriles.append([(pos, pos + n, c)])
    for k, carril in enumerate(carriles):
        pista = otio.schema.Track(name="A2" if k == 0 else f"A2.{k + 1}",
                                  kind=otio.schema.TrackKind.Audio)
        cursor = 0
        for ini_f, fin_f, c in carril:
            if ini_f > cursor:
                pista.append(_hueco(ini_f - cursor, fps))
            pista.append(c)
            cursor = fin_f
        pistas.append(pista)

    if version.musica is not None and total > 0:
        ruta = _buscar(inv.musica, version.musica.archivo, "Música")
        a3 = otio.schema.Track(name="A3", kind=otio.schema.TrackKind.Audio)
        dur = _duracion_audio(ruta)
        a3.append(otio.schema.Clip(
            name=f"música: {version.musica.archivo}",
            source_range=_rango(0.0, min(total, max(1, round(dur * fps))), fps),
            media_reference=_referencia(ruta, dur, fps)))
        pistas.append(a3)

    tl = otio.schema.Timeline(name=nombre)
    tl.tracks.extend(pistas)
    return tl


def exportar(pieza: Pieza, inv: Inventario, montaje: Montaje, fps: int) -> list[Path]:
    """Escribe por versión y orientación presente: `<v>_premiere_<o>.xml` y `<v>_resolve_<o>.fcpxml`."""
    orientaciones = [o for o in ORIENTACIONES if any(o in c.camaras for c in inv.clips)]
    salidas: list[Path] = []
    for nombre, version in montaje.versiones.items():
        for orient in orientaciones:
            tl = timeline_otio(inv, version, nombre, fps, orient)
            for sufijo, adaptador, editor in (
                    (f"{nombre}_premiere_{orient}.xml", "fcp_xml", "Premiere"),
                    (f"{nombre}_resolve_{orient}.fcpxml", "fcpx_xml", "DaVinci Resolve")):
                destino = ruta_escribible(pieza, pieza.entregables / sufijo)
                destino.parent.mkdir(parents=True, exist_ok=True)
                try:
                    otio.adapters.write_to_file(tl, str(destino), adapter_name=adaptador)
                except Exception as e:  # los adaptadores lanzan tipos variados
                    destino.unlink(missing_ok=True)
                    raise RuntimeError(
                        f"No se pudo exportar el proyecto para {editor} "
                        f"({sufijo}): {e}") from e
                salidas.append(destino)
    return salidas
