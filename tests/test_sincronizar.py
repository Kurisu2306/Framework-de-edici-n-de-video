from pathlib import Path

import pytest

from estudio.ffmpeg import ejecutar
from estudio.inventario import Camara, Clip, Inventario
from estudio.sincronizar import calcular_desfase, sincronizar
from sinteticos import crear_toma


def _cam(ruta, ancho, alto, orient, normalizado=None):
    return Camara(ruta=ruta, ancho=ancho, alto=alto, fps=30, duracion=6.0, vfr=False,
                  orientacion=orient, normalizado=normalizado)


def _par(tmp, desfase, semilla_otra=1, semilla_ref=1):
    ref = crear_toma(tmp / "ref.mp4", 160, 90, 6, patron_audio_semilla=semilla_ref)
    otra = crear_toma(tmp / "otra.mp4", 90, 160, 6, patron_audio_semilla=semilla_otra,
                      desfase=desfase)
    return ref, otra


def test_desfase_conocido(tmp):
    ref, otra = _par(tmp, 0.42)
    d, conf = calcular_desfase(ref, otra)
    assert d == pytest.approx(0.42, abs=0.02)
    assert conf > 0.5


def test_desfase_negativo(tmp):
    ref, otra = _par(tmp, -1.3)
    d, conf = calcular_desfase(ref, otra)
    assert d == pytest.approx(-1.3, abs=0.02)
    assert conf > 0.5


def test_desfase_con_volumen_distinto(tmp):
    ref, otra = _par(tmp, 0.42)
    baja = tmp / "otra_baja.mp4"
    ejecutar(["-i", otra, "-c:v", "copy", "-af", "volume=-12dB", baja])
    d, conf = calcular_desfase(ref, baja)
    assert d == pytest.approx(0.42, abs=0.02)
    assert conf > 0.5


def test_sin_relacion(tmp):
    ref, otra = _par(tmp, 0.0, semilla_otra=99, semilla_ref=1)
    _, conf = calcular_desfase(ref, otra)
    assert conf < 0.3


def _inv(ref, otra, ref_norm=None):
    clip = Clip(id="E01_T02", escena="1", toma="2",
                camaras={"horizontal": _cam(ref, 160, 90, "horizontal", ref_norm),
                         "vertical": _cam(otra, 90, 160, "vertical")},
                desfases={"horizontal": 0.0}, referencia="horizontal")
    return Inventario(clips=[clip])


def test_sincronizar_rellena_desfases_sin_mutar(tmp):
    ref, otra = _par(tmp, 0.42)
    inv = _inv(ref, otra)
    out = sincronizar(inv)
    assert out is not inv
    assert out.clips[0].desfases["horizontal"] == 0.0
    assert out.clips[0].desfases["vertical"] == pytest.approx(0.42, abs=0.02)
    assert "vertical" not in inv.clips[0].desfases
    assert out.avisos == []


def test_sincronizar_usa_normalizado(tmp):
    ref, otra = _par(tmp, 0.42)
    inv = _inv(tmp / "no_existe.mp4", otra, ref_norm=ref)
    out = sincronizar(inv)
    assert out.clips[0].desfases["vertical"] == pytest.approx(0.42, abs=0.02)


def test_sincronizar_sin_relacion_avisa(tmp):
    ref, otra = _par(tmp, 0.0, semilla_otra=99)
    out = sincronizar(_inv(ref, otra))
    assert len(out.avisos) == 1
    assert "E01_T02" in out.avisos[0] and "sincronización dudosa" in out.avisos[0]


def test_sincronizar_una_camara(tmp):
    ref, _ = _par(tmp, 0.0)
    clip = Clip(id="E01_T01", escena="1", toma="1",
                camaras={"horizontal": _cam(ref, 160, 90, "horizontal")},
                desfases={}, referencia="horizontal")
    out = sincronizar(Inventario(clips=[clip]))
    assert out.clips[0].desfases == {"horizontal": 0.0}
