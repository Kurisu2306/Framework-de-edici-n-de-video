"""Exportación a Premiere / Resolve (pieza sintética, sin red)."""
from pathlib import Path

import opentimelineio as otio
import pytest

from estudio.config import Config
from estudio.exportar import exportar, timeline_otio
from estudio.inventario import crear_inventario
from estudio.montaje import Corte, Montaje, Musica, TramoLocucion, VersionMontaje
from estudio.normalizar import normalizar
from estudio.rutas import Pieza
from estudio.sincronizar import sincronizar
from sinteticos import crear_pieza, crear_toma

FPS = 30
DESFASE = 0.42


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("exportar")
    pieza = crear_pieza(tmp, escenas=2, tomas=1)
    crear_toma(pieza.bruto / "E02_T01_V.mp4", 180, 320, 3.0,
               patron_audio_semilla=2, desfase=DESFASE)
    inv = sincronizar(normalizar(pieza, crear_inventario(pieza, Config(proyectos=tmp))))
    return pieza, inv


def _montaje(pieza: Pieza) -> Montaje:
    v = VersionMontaje(
        cortes=[Corte("E01_T01", 0.5, 2.0), Corte("E02_T01", 0.3, 1.8, audio=False)],
        locucion=[TramoLocucion("clip:E01_T01", 0.0, 1.0, 0.5)],
        musica=None)
    return Montaje(versiones={"completa": v})


def _v1(tl):
    return [t for t in tl.tracks if t.name == "V1"][0]


def test_timeline_cortes(base):
    pieza, inv = base
    v = _montaje(pieza).versiones["completa"]
    tl = timeline_otio(inv, v, "completa", FPS, "vertical")
    clips = [c for c in _v1(tl) if isinstance(c, otio.schema.Clip)]
    assert len(clips) == len(v.cortes)
    clip = {c.id: c for c in inv.clips}["E01_T01"]
    esperado = round((0.5 + clip.desfases["vertical"]) * FPS)
    assert clips[0].source_range.start_time.value == esperado
    assert clips[0].source_range.start_time.rate == FPS
    # segundo clip: desfase propio de la cámara vertical
    assert clips[1].source_range.start_time.value == round((0.3 + DESFASE) * FPS)
    a1 = [t for t in tl.tracks if t.name == "A1"][0]
    assert isinstance(a1[1], otio.schema.Gap)
    assert [t.name for t in tl.tracks] == ["V1", "A1", "A2"]


def test_timeline_musica_y_una_camara(base, tmp_path):
    pieza, _ = base
    pieza.musica.mkdir(exist_ok=True)
    from estudio.ffmpeg import ejecutar
    ejecutar(["-f", "lavfi", "-i", "sine=f=440:d=5", str(pieza.musica / "m.wav")])
    inv2 = crear_inventario(pieza, Config(proyectos=tmp_path))
    v = VersionMontaje(cortes=[Corte("E01_T01", 0.5, 2.0)], musica=Musica("musica/m.wav"))
    tl = timeline_otio(inv2, v, "completa", FPS, "horizontal")
    a3 = [t for t in tl.tracks if t.name == "A3"][0]
    assert a3[0].source_range.duration.value == round(1.5 * FPS)
    assert "/musica/" in a3[0].media_reference.target_url


def test_exportar_archivos_validos(base):
    pieza, inv = base
    rutas = exportar(pieza, inv, _montaje(pieza), FPS)
    nombres = sorted(p.name for p in rutas)
    assert nombres == ["completa_premiere_horizontal.xml", "completa_premiere_vertical.xml",
                       "completa_resolve_horizontal.fcpxml", "completa_resolve_vertical.fcpxml"]
    for p in rutas:
        assert p.parent == pieza.entregables.resolve() and p.is_file()
        tl = otio.adapters.read_from_file(str(p))
        clips = [c for t in tl.tracks if t.kind == otio.schema.TrackKind.Video
                 for c in t if isinstance(c, otio.schema.Clip)]
        assert len(clips) == 2
        for c in clips:
            assert "/bruto/" in c.media_reference.target_url
